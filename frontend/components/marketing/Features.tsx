// frontend/components/marketing/Features.tsx
import {
  CalendarCheck,
  Clock,
  Database,
  MessageCircle,
  PhoneCall,
  PhoneMissed,
  Share2,
  UserCheck,
  Users,
} from 'lucide-react';

const STEPS = [
  {
    number: '01',
    title: 'מחברים מקורות לידים בדקות',
    description:
      'חיבור ישיר למודעות פייסבוק ואינסטגרם או לכל דף נחיתה באמצעות Webhook מאובטח — בלי כלים צד ג׳ ובלי קוד.',
  },
  {
    number: '02',
    title: 'מגדירים את הידע והשפה של העסק',
    description:
      'מזינים מחירון, שעות פעילות, מדיניות ביטולים ושאלות נפוצות. ה־AI עונה אך ורק מתוך המידע שאישרת.',
  },
  {
    number: '03',
    title: 'מקבלים לידים מסוננים ומוכנים לשיחה',
    description:
      'כל פנייה נענית בוואטסאפ העסקי תוך שניות, וכשמגיע רגע הסגירה או שאלה מורכבת — השליטה עוברת אליך.',
  },
];

const CAPABILITIES = [
  {
    icon: Clock,
    title: 'מענה מיידי 24/7',
    description: 'פנייה ראשונה לליד תוך שניות מרגע השארת הפרטים, גם בערב ובסופי שבוע.',
  },
  {
    icon: PhoneCall,
    title: 'מספר וואטסאפ עסקי נפרד',
    description: 'הפרדה מלאה בין הטלפון האישי שלך לבין שיחות העסק, על גבי WhatsApp Cloud API הרשמי.',
  },
  {
    icon: UserCheck,
    title: 'שליטה אנושית ואישורים',
    description: 'ניתן לעבור לשיחה ידנית בכל שלב או לאשר הצעות פגישה לפני שליחה ללקוח.',
  },
  {
    icon: Database,
    title: 'בידוד מידע מלא לכל עסק',
    description: 'כל לקוח פועל במרחב נתונים מבודד לחלוטין עם בקרות פרטיות והגנה על מידע רגיש.',
  },
  {
    icon: MessageCircle,
    title: 'חיבור WhatsApp בקליק',
    description:
      'Embedded Signup מחבר את WhatsApp Business, עם Coexistence שמאפשר להמשיך להשתמש גם באפליקציה.',
  },
  {
    icon: CalendarCheck,
    title: 'קביעת פגישות ב־WhatsApp Flows',
    description:
      'טפסים אינטראקטיביים ותשובות מהירות עוזרים ללקוחות לבחור מועד ולשריין פגישה מתוך השיחה.',
  },
  {
    icon: PhoneMissed,
    title: 'חוזרים למי שפספסנו',
    description: 'שיחה שלא נענתה מפעילה הודעת WhatsApp יזומה כדי להחזיר את הלקוח לשיחה.',
  },
  {
    icon: Share2,
    title: 'Meta בכל הערוצים',
    description:
      'קליטת הודעות Instagram ו־Facebook לצד Meta CAPI שמחזיר נתוני המרה לקמפיינים.',
  },
  {
    icon: Users,
    title: 'תיבת צוות ועמידה ב־SLA',
    description:
      'תיבת דואר משותפת, חלוקת לידים בסבב והתראות כשהטיפול חורג מזמן השירות שהוגדר.',
  },
];

export default function Features() {
  return (
    <section
      id="how-it-works"
      dir="rtl"
      className="py-20 md:py-24 bg-[#070F1C] border-y border-white/[0.07] text-slate-100"
    >
      <div className="max-w-6xl mx-auto px-6">
        {/* Three-step workflow */}
        <div className="max-w-2xl mb-14">
          <p className="text-sm font-semibold text-emerald-400 mb-2">איך זה עובד</p>
          <h2 className="text-3xl md:text-4xl font-black text-white tracking-tight mb-4">
            משרד עסקי מסודר בוואטסאפ, בלי עבודה ידנית מיותרת.
          </h2>
          <p className="text-slate-400 text-lg leading-relaxed">
            במקום לרדוף אחרי לידים בין שיחות עבודה, המערכת מנהלת את הסינון הראשוני
            ומרכזת הכול בלוח בקרה אחד.
          </p>
        </div>

        <div className="grid md:grid-cols-3 gap-6 mb-16">
          {STEPS.map((step) => (
            <div
              key={step.number}
              className="p-7 rounded-2xl bg-[#0B1322] border border-white/[0.08] hover:border-emerald-400/30 transition-colors"
            >
              <span className="inline-block text-xs font-mono font-bold text-emerald-400 bg-emerald-400/10 border border-emerald-400/20 px-2.5 py-1 rounded-md mb-5">
                {step.number}
              </span>
              <h3 className="text-xl font-bold text-white mb-2.5">{step.title}</h3>
              <p className="text-sm text-slate-400 leading-relaxed">{step.description}</p>
            </div>
          ))}
        </div>

        {/* Core platform capabilities */}
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {CAPABILITIES.map(({ icon: Icon, title, description }) => (
            <div
              key={title}
              className="p-6 rounded-xl bg-white/[0.02] border border-white/[0.07] flex flex-col gap-3"
            >
              <div className="w-10 h-10 rounded-lg bg-emerald-400/10 border border-emerald-400/20 flex items-center justify-center text-emerald-400">
                <Icon className="w-5 h-5" />
              </div>
              <h3 className="text-base font-bold text-white">{title}</h3>
              <p className="text-sm text-slate-400 leading-relaxed">{description}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
