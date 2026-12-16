#!/usr/bin/env python3
"""Compare the actual 4.4 workingset functions before and after the overlay.

Usage: python3 test-workingset-shadow.py KERNEL 0014-fix-workingset-shadow-tags.patch [--base REV]
Host only. Temporary C harnesses provide zone/page storage and convert BUG_ON
into a deterministic process exit. No kernel files or Git indexes are modified.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("kernel", type=Path)
parser.add_argument("patch", type=Path)
parser.add_argument("--base", default="ae412bd1d48eadbe73395243cf7dd84989da61a3")
args = parser.parse_args()
kernel = args.kernel.resolve()
patch = args.patch.resolve()
env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")
for key in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_PREFIX"):
    env.pop(key, None)


def run(*argv, cwd, ok=0):
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True)
    if proc.returncode != ok:
        raise SystemExit(f"{argv}: exit {proc.returncode}, expected {ok}\n{proc.stdout}{proc.stderr}")
    return proc.stdout


def source(name):
    return run("git", "show", args.base + ":" + name, cwd=kernel)


def function(text, name):
    m = re.search(r"^static inline (?:int|void) " + name + r"\([^\n]*\)\n\{.*?^\}", text, re.M | re.S)
    if not m:
        raise SystemExit("Cannot locate " + name)
    return m[0]


def extract(workingset, radix):
    constants = []
    for ident in ("INDIRECT_PTR", "EXCEPTIONAL_ENTRY", "EXCEPTIONAL_SHIFT"):
        constants.append(re.search(r"^#define RADIX_TREE_" + ident + r"\s+\S+", radix, re.M)[0])
    functions = [function(radix, "radix_tree_" + name)
                 for name in ("is_indirect_ptr", "deref_retry", "exceptional_entry", "replace_slot")]
    start = workingset.index("#define EVICTION_SHIFT")
    end = workingset.index("\n}", workingset.index("void workingset_activation(", start)) + 2
    return "\n".join(constants + functions + [workingset[start:end]])


HEADER = r"""
#include <stdbool.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>

#define __read_mostly
#define unlikely(condition) (condition)
#define rcu_assign_pointer(slot, item) ((slot) = (item))
#define BUG_ON(condition) do { if (condition) { \
    printf("BUG_ON(" #condition ") tag=%lu\n", (unsigned long)item & 3UL); \
    exit(99); \
} } while (0)
#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "line %d failed " #expr "\n", __LINE__); exit(1); \
} } while (0)
enum { WORKINGSET_REFAULT, WORKINGSET_ACTIVATE, WORKINGSET_RESTORE, NR_ACTIVE_FILE };
struct zone { unsigned long inactive_age, active, counts[3]; int nid, zid; };
struct node { struct zone node_zones[1 << ZONES_SHIFT]; };
static struct node nodes[1 << NODES_SHIFT];
struct page { struct zone *zone; bool workingset, active; };
struct address_space { int unused; };
#define NODE_DATA(n) (&nodes[(n)])
#define zone_to_nid(z) ((z)->nid)
#define zone_idx(z) ((z)->zid)
#define atomic_long_inc_return(a) (++*(a))
#define atomic_long_inc(a) (++*(a))
#define atomic_long_read(a) (*(a))
#define inc_zone_state(z, c) ((z)->counts[(c)]++)
#define zone_page_state(z, c) ((z)->active)
#define page_zone(p) ((p)->zone)
#define PageWorkingset(p) ((p)->workingset)
#define SetPageWorkingset(p) ((p)->workingset = true)
#define SetPageActive(p) ((p)->active = true)
"""

MAIN = r"""
static void test(struct zone *zone, bool hot, unsigned long age, unsigned int order)
{
    struct page old = { .zone = zone, .workingset = hot };
    struct zone *decoded = NULL;
    unsigned long eviction = 0;
    bool restored = !hot;
    void *slot = &old;

    bucket_order = order;
    zone->inactive_age = age - 1;
    void *shadow = workingset_eviction(NULL, &old);
    /* This is the unchanged guard hit in page_cache_tree_delete(). */
    radix_tree_replace_slot(&slot, shadow);
    CHECK(slot == shadow && radix_tree_exceptional_entry(slot));
    CHECK(!radix_tree_deref_retry(slot) && !radix_tree_is_indirect_ptr(slot));
    CHECK(((unsigned long)slot & 3UL) == RADIX_TREE_EXCEPTIONAL_ENTRY);
    CHECK((((unsigned long)slot >> RADIX_TREE_EXCEPTIONAL_SHIFT) & 1UL) == hot);
    unpack_shadow(slot, &decoded, &eviction, &restored);
    CHECK(decoded == zone && restored == hot);
    CHECK(eviction == (((age >> order) & EVICTION_MASK) << order));

    /* Check activation precisely at and one event beyond the threshold.
       Unsigned subtraction also exercises timestamp and inactive_age wraps. */
    for (unsigned int delta = 4; delta <= 5; ++delta) {
        struct page next = { .zone = zone };
        zone->active = 4;
        zone->inactive_age = eviction + delta - 1;
        workingset_activation(&next);
        zone->counts[0] = zone->counts[1] = zone->counts[2] = 0;
        workingset_refault(&next, slot);
        CHECK(next.active == (delta == 4));
        CHECK(next.workingset == (hot && delta == 4));
        CHECK(zone->counts[WORKINGSET_REFAULT] == 1);
        CHECK(zone->counts[WORKINGSET_ACTIVATE] == next.active);
        CHECK(zone->counts[WORKINGSET_RESTORE] == next.workingset);
    }
}

int main(void)
{
    const unsigned long ages[] = {
        0, 1, 2, 7, 17, EVICTION_MASK - 1, EVICTION_MASK,
        EVICTION_MASK + 1, ULONG_MAX - 1, ULONG_MAX
    };
    unsigned int cases = 0;
    CHECK(EVICTION_SHIFT == RADIX_TREE_EXCEPTIONAL_SHIFT + 1 + NODES_SHIFT + ZONES_SHIFT);
    for (int nid = 0; nid < (1 << NODES_SHIFT); nid++) {
        for (int zid = 0; zid < ZONE_COUNT; zid++) {
            struct zone *zone = &nodes[nid].node_zones[zid];
            zone->nid = nid;
            zone->zid = zid;
            for (unsigned int order = 0; order <= 4; order++) {
                for (size_t i = 0; i < sizeof(ages)/sizeof(ages[0]); i++) {
                    for (int hot = 0; hot <= 1; hot++) {
                        test(zone, hot, ages[i], order);
                        cases++;
                    }
                }
            }
        }
    }
    printf("PASS %u shadow round trips and %u refaults\n", cases, cases * 2);
    return 0;
}
"""

with tempfile.TemporaryDirectory(prefix="workingset-shadow-") as tmp:
    root = Path(tmp)
    env["TMPDIR"] = str(root)
    mm = root / "mm/workingset.c"
    mm.parent.mkdir()
    before = source("mm/workingset.c")
    radix = source("include/linux/radix-tree.h")
    mm.write_text(before)
    touched = run("git", "apply", "--numstat", str(patch), cwd=root).strip().splitlines()
    if len(touched) != 1 or touched[0].split("\t")[-1] != "mm/workingset.c":
        raise SystemExit("Expected a single-file workingset patch")
    run("git", "apply", "--whitespace=error-all", str(patch), cwd=root)
    after = mm.read_text()
    run("git", "apply", "--reverse", str(patch), cwd=root)
    if mm.read_text() != before:
        raise SystemExit("Patch reversal changed original code")
    for label, text, zid_bits, nid_bits, zones in (
        ("old sagit", before, 2, 0, 3),
        ("fixed sagit", after, 2, 0, 3),
        ("fixed single-zone", after, 0, 0, 1),
        ("fixed test NUMA", after, 2, 3, 4),
    ):
        src = root / "test.c"
        exe = root / "test"
        src.write_text(HEADER + "\n" + extract(text, radix) + "\n" + MAIN)
        run(os.environ.get("CC", "clang"), "-std=c11", "-Wall", "-Wextra", "-Werror",
            "-Wno-unused-parameter", "-O2", f"-DZONES_SHIFT={zid_bits}",
            f"-DNODES_SHIFT={nid_bits}", f"-DZONE_COUNT={zones}",
            str(src), "-o", str(exe), cwd=root)
        out = run(str(exe), cwd=root, ok=99 if text == before else 0).strip()
        if text == before and out != "BUG_ON(radix_tree_is_indirect_ptr(item)) tag=3":
            raise SystemExit("Wrong baseline fault: " + out)
        print(label, out)
