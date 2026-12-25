package gamm.telefon;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.*;
import android.view.*;
import android.widget.*;

final class Gorunum {
  private Gorunum() {}
  static int dp(Context c, int n) { return Math.round(n * c.getResources().getDisplayMetrics().density); }
  static LinearLayout kutu(Context c, int yon, int ara) { LinearLayout l = new LinearLayout(c); l.setOrientation(yon); l.setGravity(Gravity.CENTER); l.setPadding(dp(c, ara), dp(c, ara), dp(c, ara), dp(c, ara)); return l; }
  static TextView yazi(Context c, String s, int boy, int renk) { TextView t = new TextView(c); t.setText(s); t.setTextSize(boy); t.setTextColor(renk); t.setGravity(Gravity.CENTER); t.setPadding(0, dp(c, 6), 0, dp(c, 6)); return t; }
  static Button dugme(Context c, String s, int zemin, Runnable r) { Button b = new Button(c); b.setText(s); b.setAllCaps(false); b.setTextSize(17); b.setTypeface(Typeface.DEFAULT_BOLD); b.setTextColor(0xffffffff); GradientDrawable g = new GradientDrawable(); g.setColor(zemin); g.setCornerRadius(dp(c, 40)); b.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x44ffffff), g, null)); b.setMinHeight(dp(c, 58)); b.setPadding(dp(c, 24), 0, dp(c, 24), 0); b.setOnClickListener(v -> r.run()); LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT); p.setMargins(dp(c, 8), dp(c, 8), dp(c, 8), dp(c, 8)); b.setLayoutParams(p); return b; }
  static View kure(Context c, int boy) { View v = new View(c); GradientDrawable g = new GradientDrawable(); g.setShape(GradientDrawable.OVAL); g.setGradientType(GradientDrawable.RADIAL_GRADIENT); g.setGradientCenter(.38f, .32f); g.setGradientRadius(dp(c, boy) * .75f); g.setColors(new int[]{0xffffd1ad, 0xffff9d5c, 0xff3a2114}); v.setBackground(g); LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(dp(c, boy), dp(c, boy)); p.setMargins(0, dp(c, 20), 0, dp(c, 24)); v.setLayoutParams(p); return v; }
}
