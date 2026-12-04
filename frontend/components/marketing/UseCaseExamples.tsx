// frontend/components/marketing/UseCaseExamples.tsx
import { CheckCheck } from 'lucide-react';

const EXAMPLES = [
  {
    industry: 'סטודיו יוגה ופילאטיס',
    customerLabel: 'לקוחה',
    customerMessage: 'היי, אפשר לבטל את האימון של מחר בבוקר ולהעביר ליום חמישי?',
    botReply:
      'היי, בשמחה. לפי נהלי הסטודיו ביטול לאימון בוקר פתוח עד 23:00, כך שאין בעיה. לשריין לך את השיעור של חמישי ב־08:30?',
    time: '19:42',
  },
  {
    industry: 'תיווך ונדל״ן',
    customerLabel: 'מתעניין',
    customerMessage: 'ראיתי את המודעה על הדירה ברוטשילד, עדיין רלוונטית?',
    botReply:
      'שלום דני, הנכס אכן זמין. מדובר בדירת 4 חדרים במחיר מבוקש של 4.2M ₪. האם זה בטווח התקציב שלך כדי שנתאם ביקור?',
    time: '11:08',
  },
  {
    industry: 'שירותי בית ותחזוקה',
    customerLabel: 'לקוח',
    customerMessage: 'יש לי נזילה מתחת לכיור במטבח, יש זמינות היום?',
    botReply:
      'היי, ראיתי את הפנייה. תוכל לשלוח כאן תמונה קצרה של האזור ואת כתובתך? כך נוכל להעריך את התיקון ולתאם הגעה כבר היום.',
    time: '14:25',
  },
  {
    industry: 'קביעת פגישות ב־WhatsApp',
    customerLabel: 'לקוחה',
    customerMessage: 'אפשר לקבוע שיחת היכרות לשבוע הבא?',
    botReply:
      'בשמחה! בחרי מועד פנוי: יום ראשון ב־10:00, שני ב־12:30 או רביעי ב־16:00. לאחר הבחירה הפגישה תישמר ביומן.',
    time: '09:18',
  },
  {
    industry: 'שיחה שלא נענתה',
    customerLabel: 'לקוח',
    customerMessage: 'ניסיתי להתקשר ולא הצלחתי להשיג אתכם.',
    botReply:
      'מתנצלים שפספסנו אותך. אפשר לכתוב כאן במה נוכל לעזור, או לבחור זמן ונחזור אליך בהקדם.',
    time: '16:07',
  },
];

export default function UseCaseExamples() {
  return (
    <section dir="rtl" className="py-20 md:py-24 bg-[#050B14] text-slate-100">
      <div className="max-w-6xl mx-auto px-6">
        <div className="max-w-2xl mb-14">
          <p className="text-sm font-semibold text-cyan-400 mb-2">דוגמאות מהשטח</p>
          <h2 className="text-3xl md:text-4xl font-black text-white tracking-tight mb-4">
            מדבר בטון ובנהלים של העסק שלך.
          </h2>
          <p className="text-slate-400 text-lg leading-relaxed">
            שיחה עם מתאמנת בסטודיו לא נשמעת כמו פנייה למשרד תיווך. המערכת מאמצת את
            הסגנון, המחירון והנהלים שהגדרת בהקמה. פניות מ־WhatsApp, Instagram ו־Facebook
            מתרכזות יחד, והצוות יכול להמשיך את הטיפול בתיבה משותפת.
          </p>
        </div>

        <div className="grid md:grid-cols-3 gap-6">
          {EXAMPLES.map((item) => (
            <div
              key={item.industry}
              className="rounded-2xl bg-[#0B1322] border border-white/[0.08] overflow-hidden flex flex-col"
            >
              <div className="px-5 py-3.5 bg-[#0E182B] border-b border-white/[0.07] flex items-center justify-between">
                <span className="text-sm font-bold text-white">{item.industry}</span>
                <span className="text-[11px] font-medium text-emerald-400">מענה אוטומטי</span>
              </div>

              <div className="p-5 space-y-3.5 text-sm flex-1 flex flex-col justify-between bg-[#08101E]">
                <div className="space-y-3.5">
                  <div className="bg-[#131F35] border border-white/[0.07] rounded-2xl rounded-tr-sm p-3.5 max-w-[90%] ml-auto">
                    <p className="text-[11px] text-slate-400 mb-1">{item.customerLabel}</p>
                    <p className="text-slate-200 leading-relaxed">{item.customerMessage}</p>
                  </div>

                  <div className="bg-emerald-500/12 border border-emerald-400/20 rounded-2xl rounded-tl-sm p-3.5 max-w-[94%] mr-auto">
                    <p className="text-[11px] text-emerald-300 mb-1">הסוכן העסקי</p>
                    <p className="text-slate-100 leading-relaxed">{item.botReply}</p>
                    <div className="mt-1.5 flex items-center justify-end gap-1 text-[11px] text-emerald-300/80">
                      <span>{item.time}</span>
                      <CheckCheck className="w-3.5 h-3.5 text-cyan-400" />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
