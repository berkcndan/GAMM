package gamm.telefon;

import android.content.*;

/** Telefon açılınca ya da uygulama güncellenince dinlemeyi yeniden başlatır. */
public class Acilis extends BroadcastReceiver {
  @Override public void onReceive(Context c, Intent i) { if (Intent.ACTION_BOOT_COMPLETED.equals(i.getAction()) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(i.getAction())) Dinle.baslat(c); }
}
