// frontend/app/(marketing)/privacy/page.tsx
import { Metadata } from "next";

export const metadata: Metadata = {
  title: "מדיניות פרטיות | MyLeads AI",
  description:
    "מדיניות הפרטיות של MyLeads AI — פירוט איסוף המידע, אבטחת הנתונים, ספקי המשנה וזכויות המשתמשים.",
};

export default function PrivacyPage() {
  return (
    <div
      className="max-w-4xl mx-auto px-6 py-16 text-slate-200 leading-relaxed"
      dir="rtl"
    >
      <h1 className="text-3xl md:text-4xl font-bold mb-3 text-white">
        מדיניות פרטיות
      </h1>
      <p className="text-sm text-slate-400 mb-10 border-b border-white/10 pb-4">
        עודכן לאחרונה: דצמבר 2026
      </p>

      <div className="space-y-8 text-slate-300">
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            1. כללי וזהות מפעיל המערכת
          </h2>
          <p>
            מדיניות פרטיות זו מפרטת כיצד פלטפורמת{" "}
            <strong className="text-white">MyLeads AI</strong> (המופעלת בכתובת{" "}
            <span dir="ltr">my-leads.app</span> על ידי שי מרדכי) אוספת, מעבדת
            ושומרת מידע אישי במסגרת מתן שירותי קליטת לידים ומענה עסקי אוטומטי
            בוואטסאפ. השימוש במערכת כפוף להסכמתך למדיניות זו ולתנאי השימוש.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            2. סוגי המידע הנאספים
          </h2>
          <ul className="list-disc pr-6 space-y-2">
            <li>
              <strong className="text-white">מידע של בעלי עסקים (לקוחות המערכת):</strong>{" "}
              שם מלא, כתובת דוא&quot;ל, פרטי העסק, מאגר הידע וההנחיות המוזנים
              למערכת, ונתוני עסקאות מנוי (ללא שמירת פרטי כרטיס אשראי מלאים
              בשרתי המערכת).
            </li>
            <li>
              <strong className="text-white">מידע של לידים (לקוחות קצה):</strong>{" "}
              שם, מספר טלפון, מקור ההגעה (כגון פייסבוק, אינסטגרם או דף נחיתה)
              ותוכן ההתכתבות בוואטסאפ. מידע זה מעובד עבור בעל העסק ובהתאם
              להגדרותיו.
            </li>
            <li>
              <strong className="text-white">נתונים טכניים ואבטחה:</strong>{" "}
              כתובת IP, סוג דפדפן ויומני פעילות (Audit Logs) הנדרשים לצורך
              אבטחת מידע, מניעת הונאות ותפעול תקין.
            </li>
          </ul>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            3. מטרות עיבוד המידע
          </h2>
          <p>
            המידע משמש אך ורק לצורך הפעלת השירות עבור בעל העסק: קליטת לידים,
            הפקת מענה עסקי אוטומטי בוואטסאפ, סינון ותיעוד פניות, הפקת נתוני
            ביצועים, חיוב מנויים, תמיכה טכנית ושמירה על אבטחת המערכת.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            4. ספקי משנה והעברת מידע מחוץ לישראל
          </h2>
          <p className="mb-3">
            אנו <strong className="text-white">לעולם איננו מוכרים או משכירים</strong>{" "}
            מידע אישי למפרסמים או לצדדים שלישיים. לצורך אספקת השירות, המערכת
            נעזרת בספקי תשתית וענן מאובטחים (שחלקם פועלים מחוץ לישראל):
          </p>
          <ul className="list-disc pr-6 space-y-2">
            <li>
              <strong className="text-white">תשתית ענן ואבטחת תעבורה:</strong>{" "}
              Hetzner (שרתים באיחוד האירופי) ו־Cloudflare (הגנת רשת ו־CDN).
            </li>
            <li>
              <strong className="text-white">עיבוד שפה טבעית (AI):</strong>{" "}
              Google Gemini API לצורך ניסוח מענה בזמן אמת (המידע מועבר דרך API
              עסקי ואינו משמש לאימון מודלים ציבוריים).
            </li>
            <li>
              <strong className="text-white">ממשק הודעות ולידים:</strong>{" "}
              Meta / WhatsApp Cloud API.
            </li>
            <li>
              <strong className="text-white">סליקת תשלומים:</strong>{" "}
              Meshulam (Grow).
            </li>
          </ul>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            5. אבטחת מידע ושמירת נתונים
          </h2>
          <p>
            המערכת מיישמת בקרות אבטחה מתקדמות, לרבות הפרדת נתונים קשיחה ברמת
            מסד הנתונים בין עסקים (Row-Level Security), הצפנת תקשורת (TLS),
            הצפנת מפתחות אינטגרציה, סינון מידע רגיש יוצא (DLP) ובקרות גישה
            מחמירות. המידע נשמר כל עוד החשבון פעיל או כנדרש על פי דין, ויימחק
            לפי דרישת בעל העסק או נושא המידע.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            6. עוגיות (Cookies)
          </h2>
          <p>
            האתר עושה שימוש בעוגיות חיוניות בלבד הנדרשות לצורך ניהול התחברות
            מאובטחת לחשבון (<span dir="ltr">access_token</span>) והגנת אבטחת מידע
            (Cloudflare). האתר אינו מפעיל עוגיות פרסום או מעקב שיווקי של צד
            שלישי.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            7. זכויות עיון, תיקון ומחיקה ויצירת קשר
          </h2>
          <p>
            בהתאם לחוק הגנת הפרטיות, התשמ&quot;א-1981 (לרבות תיקון 13), כל אדם
            זכאי לעיין במידע השמור עליו, לבקש את תיקונו או את מחיקתו. לפניות
            בנושאי פרטיות או מימוש זכויות ניתן לפנות ישירות בדוא&quot;ל:{" "}
            <a
              href="mailto:shay.mordechai@proton.me"
              className="text-emerald-400 hover:text-emerald-300 underline"
              dir="ltr"
            >
              shay.mordechai@proton.me
            </a>
            .
          </p>
        </section>
      </div>
    </div>
  );
}
