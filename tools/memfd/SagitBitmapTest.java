import android.graphics.Bitmap;
import android.os.Parcel;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;

import java.io.FileDescriptor;

/** Private synthetic pixels only. Run as the authenticated shell on a test device. */
public final class SagitBitmapTest {
    static final int ADD = 1033, GET = 1034;
    static final int SIZE_SEALS = 2 | 4, WRITE = 8, FUTURE_WRITE = 16;
    static final int SIZE = 16384;

    static boolean seals(int bits) throws Exception {
        FileDescriptor f = Os.memfd_create("sagit-bitmap-probe", 3);
        try {
            byte[] bytes = new byte[SIZE];
            if (Os.write(f, bytes, 0, SIZE) != SIZE) throw new AssertionError("short write");
            try {
                Os.fcntlInt(f, ADD, bits);
            } catch (ErrnoException e) {
                System.out.println("F_ADD_SEALS " + bits + " errno " + e.errno);
                return false;
            }
            int actual = Os.fcntlInt(f, GET, 0);
            if ((actual & bits) != bits) throw new AssertionError("missing seals");
            boolean read = false, write = false, mapping = false;
            try {
                long ptr = Os.mmap(0, SIZE, OsConstants.PROT_READ, OsConstants.MAP_SHARED, f, 0);
                Os.munmap(ptr, SIZE);
                read = true;
            } catch (ErrnoException e) {
                System.out.println("shared read errno " + e.errno);
            }
            try {
                Os.pwrite(f, bytes, 0, 1, 0);
            } catch (ErrnoException e) {
                write = e.errno == OsConstants.EPERM;
            }
            try {
                long ptr = Os.mmap(0, SIZE, OsConstants.PROT_READ | OsConstants.PROT_WRITE,
                        OsConstants.MAP_SHARED, f, 0);
                Os.munmap(ptr, SIZE);
            } catch (ErrnoException e) {
                mapping = e.errno == OsConstants.EPERM || e.errno == OsConstants.EACCES;
            }
            System.out.println("seals " + actual + " sharedRead=" + read + " denyWrite=" + write
                    + " denyWritableMap=" + mapping);
            return read && write && mapping;
        } finally {
            Os.close(f);
        }
    }

    static boolean parcel(int height, boolean immutable) {
        Bitmap pixels = Bitmap.createBitmap(64, height, Bitmap.Config.ARGB_8888);
        pixels.eraseColor(0xff0a1b2c);
        Bitmap src = immutable ? pixels.copy(Bitmap.Config.ARGB_8888, false) : pixels;
        Parcel p = Parcel.obtain();
        String label = "bytes=" + src.getByteCount() + " immutable=" + immutable;
        try {
            src.writeToParcel(p, 0);
            p.setDataPosition(0);
            Bitmap decoded = Bitmap.CREATOR.createFromParcel(p);
            if (!src.sameAs(decoded)) throw new AssertionError("pixel mismatch");
            if (p.hasFileDescriptors() != (height > 48)) throw new AssertionError("wrong path");
            System.out.println(label + " PASS fd=" + p.hasFileDescriptors());
            decoded.recycle();
            return true;
        } catch (RuntimeException e) {
            System.out.println(label + " FAIL " + e);
            return false;
        } finally {
            p.recycle();
            if (src != pixels) src.recycle();
            pixels.recycle();
        }
    }

    public static void main(String[] args) throws Exception {
        boolean future = seals(SIZE_SEALS | FUTURE_WRITE);
        seals(SIZE_SEALS | WRITE); // Record legacy behavior, including 4.4 read-only mapping failures.
        boolean ok = future;
        for (int h : new int[]{47, 48, 49, 256, 1024}) {
            ok &= parcel(h, false);
            ok &= parcel(h, true);
        }
        if (!ok) System.exit(1);
    }
}
