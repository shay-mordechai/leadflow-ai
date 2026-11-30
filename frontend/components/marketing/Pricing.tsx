// frontend/components/marketing/Pricing.tsx
import Link from 'next/link';
import { Check } from 'lucide-react';

export default function Pricing() {
  return (
    <section
      id="pricing"
      dir="rtl"
      className="py-20 md:py-24 bg-[#070F1C] border-t border-white/[0.07] text-slate-100"
    >
      <div className="max-w-5xl mx-auto px-6">
        <div className="max-w-2xl mx-auto text-center mb-14">
          <p className="text-sm font-semibold text-emerald-400 mb-2">תמחור שקוף</p>
          <h2 className="text-3xl md:text-4xl font-black text-white tracking-tight mb-4">
            מתחילים בחינם, משדרגים כשמוכנים לעלות לאוויר.
          </h2>
          <p className="text-slate-400 text-lg">
            ללא התחייבות וללא עלויות הקמה נסתרות. מקימים את הסוכן, בודקים אותו בסימולטור,
            ומחברים מספר עסקי כשמרגישים מוכנים.
          </p>
        </div>

        <div className="grid md:grid-cols-2 gap-6 max-w-4xl mx-auto">
          {/* Free Sandbox Plan */}
          <div className="rounded-2xl bg-[#0B1322] border border-white/[0.08] p-8 flex flex-col">
            <div className="mb-6">
              <h3 className="text-xl font-bold text-white mb-1.5">התנסות (Sandbox)</h3>
              <p className="text-sm text-slate-400">להקמת מאגר הידע ובדיקת הסוכן לפני הפעלה.</p>
            </div>

            <div className="flex items-baseline gap-2 mb-8">
              <span className="text-4xl font-black text-white">חינם</span>
            </div>

            <ul className="space-y-3.5 text-sm text-slate-300 mb-8 flex-1">
              <li className="flex items-center gap-3">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" />
                הגדרת פרופיל העסק ומאגר ידע אישי
              </li>
              <li className="flex items-center gap-3">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" />
                בדיקת שיחות בסימולטור המובנה
              </li>
              <li className="flex items-center gap-3">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" />
                לוח בקרה לניהול לידים ואישורים
              </li>
              <li className="flex items-center gap-3 text-slate-500">
                <Check className="w-4 h-4 text-slate-600 shrink-0" />
                <span className="line-through">הקצאת מספר וואטסאפ עסקי</span>
              </li>
              <li className="flex items-center gap-3 text-slate-500">
                <Check className="w-4 h-4 text-slate-600 shrink-0" />
                <span className="line-through">חיבור Webhooks לפייסבוק, אינסטגרם ודפי נחיתה</span>
              </li>
            </ul>

            <Link
              href="/register"
              className="block w-full py-3.5 rounded-xl border border-white/15 hover:border-white/30 hover:bg-white/[0.04] text-white text-center font-semibold text-sm transition-colors"
            >
              התחילו בחינם
            </Link>
          </div>

          {/* Pro Plan */}
          <div className="rounded-2xl bg-[#0D192B] border border-emerald-400/40 p-8 relative flex flex-col shadow-xl shadow-emerald-950/30">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h3 className="text-xl font-bold text-white mb-1.5">PRO</h3>
                <p className="text-sm text-slate-300">המערכת המלאה לעסק פעיל מקצה לקצה.</p>
              </div>
              <span className="text-xs font-bold text-slate-950 bg-emerald-400 px-3 py-1 rounded-full shrink-0">
                מומלץ
              </span>
            </div>

            <div className="flex items-baseline gap-2 mb-8">
              <span className="text-4xl font-black text-white">499 ₪</span>
              <span className="text-sm text-slate-400">/ לחודש</span>
            </div>

            <ul className="space-y-3.5 text-sm text-slate-200 mb-8 flex-1">
              <li className="flex items-center gap-3">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" />
                כל היכולות של מסלול ההתנסות
              </li>
              <li className="flex items-center gap-3">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" />
                הקצאה אוטומטית של מספר וואטסאפ עסקי
              </li>
              <li className="flex items-center gap-3">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" />
                חיבור רשמי ל־WhatsApp Business API
              </li>
              <li className="flex items-center gap-3">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" />
                קליטת לידים ישירה מפייסבוק, אינסטגרם ודפי נחיתה
              </li>
              <li className="flex items-center gap-3">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" />
                מעבר חלק לנציג אנושי ואישורי פגישות מתוך הדאשבורד
              </li>
            </ul>

            <Link
              href="/register?plan=pro"
              className="block w-full py-3.5 rounded-xl bg-emerald-400 hover:bg-emerald-300 text-slate-950 text-center font-bold text-sm transition-colors"
            >
              שדרגו ל־PRO
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}
