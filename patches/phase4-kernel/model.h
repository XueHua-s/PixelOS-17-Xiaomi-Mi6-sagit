/* Host shims for two small tests. Never linked into the kernel. */
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define min(a,b) ((a) < (b) ? (a) : (b))
#define max(a,b) ((a) > (b) ? (a) : (b))
#define min_t(t,a,b) min((t)(a), (t)(b))
static int kstrtouint(const char *s, unsigned int base, unsigned int *v)
{
    char *end;
    unsigned long val = strtoul(s, &end, base);
    if (end == s || val > UINT_MAX || (*end && strcmp(end, "\n")))
        return -EINVAL;
    *v = val;
    return 0;
}
