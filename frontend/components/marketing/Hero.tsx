// frontend/components/marketing/Hero.tsx
import Link from 'next/link';
import { ArrowLeft, Check, CheckCheck, ShieldCheck } from 'lucide-react';

export default function Hero() {
  return (
    <section
      dir="rtl"
      className="relative pt-28 pb-20 md:pt-36 md:pb-28 bg-[#050B14] text-slate-100 overflow-hidden"
    >
      {/* Subtle radial glow aligned with brand logo palette */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 w-[720px] h-[340px] rounded-full bg-gradient-to-l from-emerald-500/12 via-teal-500/8 to-cyan-500/12 blur-3xl"
      />

      <div className="max-w-6xl mx-auto px-6 relative z-10">
        <div className="grid lg:grid-cols-12 gap-12 lg:gap-10 items-center">
          {/* Primary value proposition */}
          <div className="lg:col-span-7 text-right">
            <p className="inline-flex items-center gap-2 text-xs font-semibold tracking-wide text-emerald-300 bg-emerald-500/10 border border-emerald-400/20 px-3.5 py-1.5 rounded-full mb-6">
              <ShieldCheck className="w-4 h-4" />
              מענה עסקי אוטומטי בוואטסאפ הרשמי
            </p>

            <h1 className="text-4xl sm:text-5xl lg:text-[3.4rem] font-black text-white leading-[1.12] tracking-tight mb-6">
              כל ליד מקבל מענה תוך שניות —{' '}
              <span className="text-transparent bg-clip-text bg-gradient-to-l from-emerald-400 to-cyan-400">
                בלי לערבב את הוואטסאפ הפרטי.
              </span>
            </h1>

            <p className="text-lg sm:text-xl text-slate-400 leading-relaxed mb-8 max-w-2xl">
              MyLeads AI קולטת פניות מ־WhatsApp, אינסטגרם, פייסבוק ודפי נחיתה, פותחת שיחה
              טבעית בשפה של העסק שלך ומעבירה לצוות לידים בשלים — גם כשפספסת שיחה.
            </p>

            <div className="flex flex-col sm:flex-row gap-3.5 mb-8">
              <Link
                href="/register"
                className="inline-flex items-center justify-center gap-2 px-7 py-3.5 rounded-xl bg-emerald-400 hover:bg-emerald-300 text-slate-950 font-bold text-base transition-colors"
              >
                התחל עכשיו בחינם
                <ArrowLeft className="w-4 h-4" />
              </Link>
              <Link
                href="/#pricing"
                className="inline-flex items-center justify-center px-7 py-3.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-slate-100 font-semibold text-base border border-white/10 transition-colors"
              >
                מסלולים ומחירים
              </Link>
            </div>

            <div className="flex flex-wrap gap-x-6 gap-y-2.5 text-sm text-slate-400">
              <span className="inline-flex items-center gap-2">
                <Check className="w-4 h-4 text-emerald-400" />
                מספר וואטסאפ עסקי נפרד
              </span>
              <span className="inline-flex items-center gap-2">
                <Check className="w-4 h-4 text-emerald-400" />
                חיבור ישיר ל־Meta ולדפי נחיתה
              </span>
              <span className="inline-flex items-center gap-2">
                <Check className="w-4 h-4 text-emerald-400" />
                העברה לנציג אנושי בכל רגע
              </span>
              <span className="inline-flex items-center gap-2">
                <Check className="w-4 h-4 text-emerald-400" />
                Coexistence, תיאום פגישות ותיבת צוות משותפת
              </span>
            </div>
          </div>

          {/* Realistic WhatsApp conversation preview */}
          <div className="lg:col-span-5">
            <div className="rounded-2xl bg-[#0B1322] border border-white/10 shadow-2xl shadow-black/50 overflow-hidden">
              {/* Chat header */}
              <div className="px-5 py-4 bg-[#0E182B] border-b border-white/[0.08] flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <img
                    src="/logo-1024.jpg"
                    alt="Business WhatsApp Avatar"
                    className="w-9 h-9 rounded-full object-cover ring-1 ring-emerald-400/30"
                  />
                  <div>
                    <p className="text-sm font-bold text-white leading-tight">הקו העסקי שלך</p>
                    <p className="text-xs text-emerald-400">וואטסאפ עסקי מאומת · פעיל 24/7</p>
                  </div>
                </div>
                <span className="text-[11px] font-medium text-slate-400 bg-white/[0.05] px-2.5 py-1 rounded-md border border-white/[0.06]">
                  ליד מפייסבוק
                </span>
              </div>

              {/* Chat transcript */}
              <div className="p-5 space-y-3.5 text-sm bg-[#08101E]">
                <div className="text-center">
                  <span className="inline-block text-[11px] text-slate-400 bg-white/[0.04] px-3 py-1 rounded-full">
                    התקבלה פנייה חדשה · 10:14
                  </span>
                </div>

                {/* Outbound automated welcome */}
                <div className="bg-emerald-500/12 border border-emerald-400/20 rounded-2xl rounded-tl-sm p-3.5 max-w-[90%] mr-auto">
                  <p className="text-slate-100 leading-relaxed">
                    היי דני, תודה שהשארת פרטים במודעה שלנו. מדובר בייעוץ לשיפוץ דירה או לרכישה חדשה?
                  </p>
                  <div className="mt-1.5 flex items-center justify-end gap-1 text-[11px] text-emerald-300/80">
                    <span>10:14</span>
                    <CheckCheck className="w-3.5 h-3.5 text-cyan-400" />
                  </div>
                </div>

                {/* Customer reply */}
                <div className="bg-[#131F35] border border-white/[0.07] rounded-2xl rounded-tr-sm p-3.5 max-w-[85%] ml-auto">
                  <p className="text-slate-200 leading-relaxed">
                    דירת 4 חדרים בחיפה, רוצים להתחיל בחודש הבא. מה סדר גודל של פגישת אפיון?
                  </p>
                  <div className="mt-1.5 text-left text-[11px] text-slate-400">10:15</div>
                </div>

                {/* Grounded AI qualification reply */}
                <div className="bg-emerald-500/12 border border-emerald-400/20 rounded-2xl rounded-tl-sm p-3.5 max-w-[92%] mr-auto">
                  <p className="text-slate-100 leading-relaxed">
                    מעולה. פגישת האפיון ללא עלות ואורכת כ־30 דקות. נוח לך מחר ב־11:00 או בחמישי ב־16:00?
                  </p>
                  <div className="mt-1.5 flex items-center justify-end gap-1 text-[11px] text-emerald-300/80">
                    <span>10:15</span>
                    <CheckCheck className="w-3.5 h-3.5 text-cyan-400" />
                  </div>
                </div>
              </div>

              {/* Action status bar */}
              <div className="px-5 py-3 bg-[#0E182B] border-t border-white/[0.08] flex items-center justify-between text-xs">
                <span className="text-slate-300 font-medium">סטטוס: ליד מסונן · ממתין לאישור מועד</span>
                <span className="text-emerald-400 font-semibold">זמן תגובה: 4 שנ׳</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
