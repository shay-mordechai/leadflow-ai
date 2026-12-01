// frontend/app/(marketing)/terms/page.tsx
import { Metadata } from "next";

export const metadata: Metadata = {
  title: "תנאי שימוש | MyLeads AI",
  description:
    "תנאי השימוש של MyLeads AI — אחריות בעל העסק, עמידה בחוק התקשורת, מגבלות בינה מלאכותית ותנאי מנוי.",
};

export default function TermsPage() {
  return (
    <div
      className="max-w-4xl mx-auto px-6 py-16 text-slate-200 leading-relaxed"
      dir="rtl"
    >
      <h1 className="text-3xl md:text-4xl font-bold mb-3 text-white">
        תנאי שימוש
      </h1>
      <p className="text-sm text-slate-400 mb-10 border-b border-white/10 pb-4">
        עודכן לאחרונה: דצמבר 2026
      </p>

      <div className="space-y-8 text-slate-300">
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            1. הסכמה לתנאים והגדרת השירות
          </h2>
          <p>
            ברוכים הבאים ל־<strong className="text-white">MyLeads AI</strong>{" "}
            (<span dir="ltr">my-leads.app</span>). המערכת מספקת לעסקים תשתית
            תוכנה (SaaS) לקליטת לידים וניהול מענה עסקי אוטומטי באמצעות וואטסאפ.
            הרישום למערכת או השימוש בה מהווים הסכמה מלאה לתנאי שימוש אלו
            ולמדיניות הפרטיות.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            2. חלוקת אחריות על המידע (בעל שליטה מול מחזיק)
          </h2>
          <p>
            ביחס לנתוני הלידים ולקוחות הקצה המוזנים או נקלטים במערכת, בעל העסק
            (המשתמש) הוא <strong className="text-white">&quot;בעל השליטה במאגר&quot;</strong>{" "}
            כהגדרתו בחוק הגנת הפרטיות, ואילו מפעיל המערכת משמש כספק טכני{" "}
            <strong className="text-white">(&quot;מחזיק&quot;)</strong> המעבד את
            המידע מטעם בעל העסק ועל פי הגדרותיו בלבד.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            3. עמידה בחוק התקשורת (חוק הספאם) ואיסור שימוש לרעה
          </h2>
          <p className="mb-3">
            בעל העסק מתחייב להפעיל את המערכת אך ורק בהתאם להוראות כל דין, ובפרט:
          </p>
          <ul className="list-disc pr-6 space-y-2">
            <li>
              לפנות דרך המערכת אך ורק ללידים שהשאירו פרטים מרצונם ונתנו הסכמה
              מפורשת לקבלת פנייה, בהתאם לסעיף 30א לחוק התקשורת (בזק ושידורים),
              התשמ&quot;ב-1982.
            </li>
            <li>
              לעמוד בכללי השימוש של Meta ו־WhatsApp Business ולהימנע ממשלוח הודעות
              המוניות בלתי רצויות (ספאם), הטרדה או תוכן בלתי חוקי.
            </li>
            <li>
              בעל העסק נושא באחריות הבלעדית לכל טענה, דרישה או תביעה שתוגש
              בגין פניות שנשלחו מחשבונו ללא הסכמת הנמען.
            </li>
          </ul>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            4. הגבלת אחריות לתוכן המופק על ידי בינה מלאכותית (AI)
          </h2>
          <p>
            הודעות המערכת מנוסחות אוטומטית באמצעות מודלי בינה מלאכותית על בסיס
            מאגר הידע וההנחיות שבעל העסק הזין. אף שהמערכת כוללת בקרות למניעת
            סטייה מהמידע שהוזן, ייתכנו אי-דיוקים. על בעל העסק מוטלת האחריות
            לבדוק את הגדרות הידע ולאמת הצעות מחיר, זמינות והתחייבויות עסקיות מול
            לקוחותיו.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            5. מנויים, ביטולים והגבלת אחריות כללית
          </h2>
          <p>
            השירות ניתן כפי שהוא (AS-IS) בכפוף למכסות השימוש של המסלול שנבחר.
            ניתן לבטל מנוי מתחדש בכל עת לפני מועד החיוב הבא דרך ממשק החשבון או
            בפנייה למייל התמיכה. מפעיל המערכת לא יישא באחריות לנזקים עקיפים,
            אובדן הכנסות או שיבושים הנובעים מתקלות אצל ספקי צד שלישי (כגון Meta).
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            6. יצירת קשר
          </h2>
          <p>
            לכל שאלה או פנייה בנוגע לתנאי השימוש ניתן ליצור קשר בכתובת:{" "}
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
