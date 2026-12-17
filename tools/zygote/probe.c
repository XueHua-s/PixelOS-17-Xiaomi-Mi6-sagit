/* Query only. Neither prctl writes nor capset, fork or root access. */
extern int cap_get_bound(int);
extern int cap_max_bits(void);
extern int *__errno(void);
extern int printf(const char*, ...);
int main(void) {
    int n = cap_max_bits(), fail = 0;
    printf("libcap supported count = %d\n", n);
    for (int i=0; i<=40; i++) {
        *__errno() = 0;
        int r=cap_get_bound(i), e=*__errno();
        if(i>=36 || r<0) printf("cap_get_bound(%d)=%d errno=%d\n", i, r, e);
        if (i<n ? (r<0 || r>1) : (r!=-1 || e!=22)) fail++;
    }
    printf("probe errors %d\n", fail);
    return !!fail;
}
