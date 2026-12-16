"""Exercise the signed-APK receiver check without an Android SDK."""
import unittest

from tools.check_ant_receiver import check


DEX = """004830:  |[004830] com.dsi.ant.server.AntService.onCreate:()V
0048a4:  |0032: const-string v1, "com.dsi.ant.server.action.REQUEST_ENABLE" // string@00f6
0048ae:  |0037: const-string v1, "com.dsi.ant.server.action.REQUEST_DISABLE" // string@00f5
0048d2:  |0049: iget-object v1, v3, Lcom/dsi/ant/server/AntService;.mReceiver:Landroid/content/BroadcastReceiver; // field@0032
0048d6:  |004b: const/4 v2, #int 4 // #4
0048d8:  |004c: invoke-virtual {v3, v1, v0, v2}, Landroid/app/Service;.registerReceiver:(Landroid/content/BroadcastReceiver;Landroid/content/IntentFilter;I)Landroid/content/Intent; // method@0008
0048ee:  |0057: const-string v1, "android.bluetooth.adapter.action.STATE_CHANGED" // string@00df
0048fc:  |005e: invoke-virtual {v3, v1, v0}, Landroid/app/Service;.registerReceiver:(Landroid/content/BroadcastReceiver;Landroid/content/IntentFilter;)Landroid/content/Intent; // method@0007
004902:  |0061: return-void
      catches       : (none)
"""


class AntReceiver(unittest.TestCase):
    def test_private_mixed_filter_and_separate_protected_filter(self):
        check(DEX)

    def test_reject_unflagged_and_exported(self):
        for old, new in [('IntentFilter;I)', 'IntentFilter;)'), ('#int 4', '#int 2')]:
            with self.subTest(change=old), self.assertRaises(ValueError):
                check(DEX.replace(old, new))

    def test_reject_wrong_register_or_removed_filter(self):
        for old, new in [('v0, v2}', 'v0, v4}'), ('mReceiver:', 'mOther:'),
                         ('STATE_CHANGED', 'OTHER'), ('REQUEST_ENABLE', 'OTHER')]:
            with self.subTest(change=old), self.assertRaises(ValueError):
                check(DEX.replace(old, new))

    def test_missing_or_ambiguous_method(self):
        for dump in ['', DEX + DEX]:
            with self.assertRaises(ValueError):
                check(dump)
