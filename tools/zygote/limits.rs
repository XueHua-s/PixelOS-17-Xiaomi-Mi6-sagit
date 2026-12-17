// The runner inserts the old and new bounding loops verbatim from the patch.
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering::SeqCst};
type Capability = u32;
mod libc {
    pub const EINVAL: i32 = 22;
}
const ALL: u64 = (1 << 41) - 1;
struct Mask(u64);
impl Mask {
    fn complement(self) -> Self { Self(!self.0 & ALL) }
    fn iter(&self) -> impl Iterator<Item = Mask> + '_ {
        (0..41).filter(|b| self.0 & (1u64 << b) != 0).map(|b| Mask(1 << b))
    }
    fn bits(&self) -> u64 { self.0 }
}
struct Params { cap_bound: Option<Mask> }
mod cap {
    use super::*;
    pub static LIMIT: AtomicU32 = AtomicU32::new(38);
    pub static PRESENT: AtomicU64 = AtomicU64::new(0);
    pub static DROPPED: AtomicU64 = AtomicU64::new(0);
    pub static LAST: AtomicU32 = AtomicU32::new(0);
    pub static ERROR: AtomicU32 = AtomicU32::new(99);
    pub static ERRNO: AtomicU32 = AtomicU32::new(22);
    pub static DROP_ERROR: AtomicU32 = AtomicU32::new(99);
    #[derive(Debug)]
    pub enum CapabilityError { GetCapBoundFailure(i32) }
    pub fn cap_max_bits() -> i32 { LIMIT.load(SeqCst) as i32 }
    pub fn cap_within_bound(i: u32) -> Result<bool, CapabilityError> {
        LAST.store(i, SeqCst);
        if i == ERROR.load(SeqCst) {
            return Err(CapabilityError::GetCapBoundFailure(ERRNO.load(SeqCst) as i32));
        }
        if i >= LIMIT.load(SeqCst) {
            return Err(CapabilityError::GetCapBoundFailure(libc::EINVAL));
        }
        Ok(PRESENT.load(SeqCst) & (1 << i) != 0)
    }
    pub fn cap_drop_bound(i: u32) -> Result<(), ()> {
        if DROP_ERROR.load(SeqCst) == i { return Err(()); }
        assert_eq!(DROPPED.fetch_or(1 << i, SeqCst) & (1 << i), 0);
        Ok(())
    }
}

fn old(spawn_params: Params) {
    /* OLD */
}
fn fixed(spawn_params: Params) {
    /* NEW */
}

fn main() {
    use cap::*;
    std::panic::set_hook(Box::new(|_| {}));
    let run = |f: fn(Params), keep, present| {
        DROPPED.store(0, SeqCst);
        PRESENT.store(present, SeqCst);
        std::panic::catch_unwind(|| f(Params { cap_bound: Some(Mask(keep)) })).is_ok()
    };
    assert!(!run(old, 0, (1 << 38) - 1));
    assert_eq!(LAST.load(SeqCst), 38);
    let mut cases = 0;
    for limit in 38..=41 {
        LIMIT.store(limit, SeqCst);
        for keep in [0, 1 << 23, 1 << 37, 1 << 40, ALL, 0x5555555555] {
            for present in [0, ALL, 0xaaaaaaaaaa, 1 << 37, 1 << 38, 1 << 40] {
                assert!(run(fixed, keep, present));
                assert_eq!(DROPPED.load(SeqCst), ((1 << limit) - 1) & present & !keep);
                cases += 1;
            }
        }
    }
    LIMIT.store(38, SeqCst);
    for (index, errno) in [(37, 22), (37, 1), (38, 1), (39, 5)] {
        ERROR.store(index, SeqCst);
        ERRNO.store(errno, SeqCst);
        assert!(!run(fixed, 0, ALL));
    }
    ERROR.store(99, SeqCst);
    DROP_ERROR.store(37, SeqCst);
    assert!(!run(fixed, 0, ALL));
    LIMIT.store(0, SeqCst);
    assert!(!run(fixed, 0, ALL));
    fixed(Params { cap_bound: None });
    println!("Old loop panics at 38. PASS {cases} masks, six fatal errors, absent mask.");
}
