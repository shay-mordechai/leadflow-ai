// frontend/app/(marketing)/accessibility/page.tsx
import { Metadata } from "next";

export const metadata: Metadata = {
  title: "הצהרת נגישות | MyLeads AI",
  description:
    "הצהרת הנגישות של MyLeads AI — התאמות נגישות באתר, פרטי פטור עסק קטן ודרכי פנייה לקבלת סיוע.",
};

export default function AccessibilityPage() {
  return (
    <div
      className="max-w-4xl mx-auto px-6 py-16 text-slate-200 leading-relaxed"
      dir="rtl"
    >
      <h1 className="text-3xl md:text-4xl font-bold mb-3 text-white">
        הצהרת נגישות
      </h1>
      <p className="text-sm text-slate-400 mb-10 border-b border-white/10 pb-4">
        עודכן לאחרונה: דצמבר 2026
      </p>

      <div className="space-y-8 text-slate-300">
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            1. מחויבות לנגישות
          </h2>
          <p>
            אנו ב־<strong className="text-white">MyLeads AI</strong> רואים חשיבות
            רבה בהנגשת השירותים הדיגיטליים לכלל המשתמשים, ופועלים לאפשר חוויית
            גלישה ברורה, נוחה ושוויונית באתר ובממשק המערכת.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            2. התאמות נגישות באתר
          </h2>
          <ul className="list-disc pr-6 space-y-2">
            <li>מבנה עמודים סמנטי והיררכיית כותרות ברורה התומכת בקוראי מסך.</li>
            <li>ניגודיות צבעים גבוהה בין טקסט לרקע לקריאות מיטבית.</li>
            <li>תמיכה בניווט באמצעות מקלדת (Tab / Enter / Escape) והגדלת תצוגה בדפדפן.</li>
            <li>תיאורי טקסט חלופיים (Alt) לרכיבים גרפיים מרכזיים.</li>
          </ul>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            3. סטטוס הנגשה וסיוע אישי
          </h2>
          <p>
            בהתאם לתקנות שוויון זכויות לאנשים עם מוגבלות (התאמות נגישות לשירות),
            התשע&quot;ג-2013, העסק זכאי לפטור מהנגשה טכנולוגית מלאה של האתר בשל
            היקף פעילותו. יחד עם זאת, אנו שואפים לעמוד בהנחיות תקן ישראלי 5568
            (WCAG 2.1 ברמה AA) ככל הניתן, ונשמח להעניק סיוע אישי מלא בהרשמה,
            בהגדרת המערכת או בביצוע כל פעולה.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            4. פרטי התקשרות לפניות נגישות
          </h2>
          <p className="mb-2">
            אם נתקלתם בקושי בגלישה או בשימוש במערכת, או אם ברצונכם לקבל מידע או
            סיוע בפורמט נגיש, ניתן לפנות ישירות לאחראי הנגישות:
          </p>
          <ul className="list-disc pr-6 space-y-1">
            <li>
              <strong className="text-white">איש קשר:</strong> שי מרדכי
            </li>
            <li>
              <strong className="text-white">דוא&quot;ל:</strong>{" "}
              <a
                href="mailto:shay.mordechai@proton.me"
                className="text-emerald-400 hover:text-emerald-300 underline"
                dir="ltr"
              >
                shay.mordechai@proton.me
              </a>
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
}
