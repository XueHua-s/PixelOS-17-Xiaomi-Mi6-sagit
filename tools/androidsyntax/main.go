// Parse the actual product files with the platform's own parsers, without
// evaluating Make functions or executing any commands from the device trees.
package main

import (
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"

	mk "android/soong/androidmk/parser"
	bp "github.com/google/blueprint/parser"
)

// Android.bp variable assignments are inherited by child directories.
var scopes = make(map[string]*bp.Scope)

func scopeFor(dir string) *bp.Scope {
	if s, ok := scopes[dir]; ok {
		return s
	}
	var parent *bp.Scope
	if up := filepath.Dir(dir); up != dir {
		parent = scopeFor(up)
	}
	scopes[dir] = bp.NewScope(parent)
	return scopes[dir]
}

func check(path string) []error {
	file, err := os.Open(path)
	if err != nil {
		return []error{err}
	}
	defer file.Close()

	if filepath.Ext(path) == ".bp" {
		_, errs := bp.ParseAndEval(path, file, scopeFor(filepath.Dir(path)))
		return errs
	}
	p := mk.NewParser(path, file)
	nodes, errs := p.Parse()
	depth := 0
	for _, node := range nodes {
		if d, ok := node.(*mk.Directive); ok {
			switch d.Name {
			case "ifeq", "ifneq", "ifdef", "ifndef":
				depth++
			case "else", "endif":
				if depth == 0 {
					return append(errs, fmt.Errorf("%s: unexpected %s", p.Unpack(d.Pos()), d.Name))
				}
				if d.Name == "endif" {
					depth--
				}
			}
		}
	}
	if depth != 0 {
		errs = append(errs, fmt.Errorf("%s: unclosed Make conditional", path))
	}
	return errs
}

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "expected .bp and .mk paths")
		os.Exit(2)
	}
	rc := 0
	paths := os.Args[1:]
	sort.Slice(paths, func(i, j int) bool {
		return strings.Count(paths[i], "/") < strings.Count(paths[j], "/")
	})
	for _, path := range paths {
		for _, err := range check(path) {
			fmt.Fprintln(os.Stderr, err)
			rc = 1
		}
	}
	os.Exit(rc)
}
