// frontend/app/(marketing)/privacy/page.tsx
import { Metadata } from "next";

// Server-side SEO metadata for the privacy policy page
export const metadata: Metadata = {
  title: "מדיניות פרטיות | MyLeads AI",
  description:
    "מדיניות הפרטיות של MyLeads AI בהתאם לחוק הגנת הפרטיות ותיקון 13 — איסוף מידע, ספקי משנה, תקופות שמירה וזכויות המשתמשים.",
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
        {/* Section 1: Operator identity and role separation */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            1. כללי, זהות המפעיל וחלוקת אחריות
          </h2>
          <p className="mb-3">
            מדיניות פרטיות זו מפרטת כיצד פלטפורמת{" "}
            <strong className="text-white">MyLeads AI</strong> (המופעלת בכתובת{" "}
            <span dir="ltr">my-leads.app</span> על ידי שי מרדכי) אוספת, מעבדת
            ושומרת מידע אישי במסגרת מתן שירותי תוכנה (SaaS) לקליטת לידים וניהול
            מענה עסקי אוטומטי בוואטסאפ.
          </p>
          <p>
            ביחס לנתוני המשתמשים הנרשמים למערכת (בעלי העסקים), מפעיל המערכת
            משמש כ<strong className="text-white">בעל השליטה במאגר</strong>.
            ביחס לנתוני הלידים ולקוחות הקצה של בעלי העסקים, בעל העסק הוא בעל
            השליטה במאגר ומפעיל המערכת פועל כ
            <strong className="text-white">מחזיק (ספק טכני)</strong> המעבד את
            המידע מטעם בעל העסק ועל פי הגדרותיו בלבד.
          </p>
        </section>

        {/* Section 2: Section 11 statutory notice (voluntary provision) */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            2. חובה חוקית או הסכמה למסירת מידע
          </h2>
          <p>
            אינך מחויב על פי חוק למסור לנו מידע אישי, ומסירת המידע נעשית
            מרצונך ובהסכמתך. עם זאת, אי-מסירת המידע הנדרש לצורך פתיחת חשבון או
            חיבור אינטגרציות (כגון פרטי התקשרות או פרטי חיבור ל-WhatsApp API)
            תמנע מאיתנו את האפשרות לספק לך את השירות, להשלים את ההרשמה או להעניק
            תמיכה טכנית.
          </p>
        </section>

        {/* Section 3: Categories of personal data collected */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            3. סוגי המידע הנאספים
          </h2>
          <ul className="list-disc pr-6 space-y-2">
            <li>
              <strong className="text-white">
                מידע של בעלי עסקים (לקוחות המערכת):
              </strong>{" "}
              שם מלא, כתובת דוא&quot;ל, פרטי העסק, מאגר הידע וההנחיות המוזנים
              למערכת, ונתוני עסקאות מנוי וחשבוניות (ללא שמירת פרטי כרטיס אשראי
              מלאים בשרתי המערכת).
            </li>
            <li>
              <strong className="text-white">מידע של לידים (לקוחות קצה):</strong>{" "}
              שם, מספר טלפון, מקור ההגעה (כגון פייסבוק, אינסטגרם או דף נחיתה),
              סטטוס הטיפול ותוכן ההתכתבות בוואטסאפ.
            </li>
            <li>
              <strong className="text-white">נתונים טכניים ואבטחה:</strong>{" "}
              כתובת IP, סוג דפדפן ומערכת הפעלה, מועדי התחברות ויומני פעילות
              ואבטחה (Audit Logs) הנדרשים לתפעול תקין, מניעת הונאות ובקרת גישה.
            </li>
          </ul>
        </section>

        {/* Section 4: Processing purposes */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            4. מטרות עיבוד המידע
          </h2>
          <ul className="list-disc pr-6 space-y-2">
            <li>אספקת השירות: קליטת לידים, הפקת מענה אוטומטי בוואטסאפ וסינון פניות.</li>
            <li>ניהול חשבון הלקוח, מתן תמיכה טכנית, גבייה והפקת מסמכי חיוב.</li>
            <li>אבטחת מידע, ניטור תקלות, מניעת ניצול לרעה ועמידה בחובות חוקיות.</li>
            <li>
              שיפור אמינות וביצועי המערכת. הודעות שיווקיות יישלחו רק בכפוף
              להסכמה מפורשת ונפרדת בהתאם לסעיף 30א לחוק התקשורת, עם אפשרות הסרה
              בכל עת.
            </li>
          </ul>
        </section>

        {/* Section 5: Sub-processors and cross-border data transfers */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            5. שיתוף מידע עם ספקי משנה והעברת מידע מחוץ לישראל
          </h2>
          <p className="mb-3">
            אנו <strong className="text-white">לעולם איננו מוכרים או משכירים</strong>{" "}
            מידע אישי למפרסמים או לצדדים שלישיים. המידע משותף אך ורק במידה
            הנדרשת לאספקת השירות, לציות לצו שיפוטי או לדרישת חוק, עם ספקי
            המשנה הבאים:
          </p>
          <ul className="list-disc pr-6 space-y-2 mb-3">
            <li>
              <strong className="text-white">תשתית ענן ואבטחת תעבורה:</strong>{" "}
              Hetzner (שרתים באיחוד האירופי) ו-Cloudflare (הגנת רשת, ניתוב
              מוצפן ו-CDN).
            </li>
            <li>
              <strong className="text-white">עיבוד שפה טבעית (AI):</strong>{" "}
              Google Gemini API לניסוח מענה בזמן אמת (המידע מועבר דרך API עסקי
              ואינו משמש לאימון מודלים ציבוריים).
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
          <p>
            חלק מספקי התשתית פועלים מחוץ לישראל (באיחוד האירופי ובארצות
            הברית). כל העברת מידע מחוץ לישראל מתבצעת בהתאם לתקנות הגנת הפרטיות
            (העברת מידע אל מחוץ לישראל), אל מדינות בעלות רמת הגנה נאותה או
            בכפוף להסדרים חוזיים מחייבים (כגון Standard Contractual Clauses).
          </p>
        </section>

        {/* Section 6: Technical and organizational security controls */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            6. אבטחת מידע
          </h2>
          <p>
            המערכת מיישמת בקרות אבטחה טכנולוגיות בהתאם לתקנות הגנת הפרטיות
            (אבטחת מידע), תשע&quot;ז-2017, לרבות הפרדת נתונים קשיחה ברמת מסד
            הנתונים בין עסקים (PostgreSQL Row-Level Security), הצפנת תקשורת
            (TLS), הצפנת מפתחות אינטגרציה, סינון מידע רגיש יוצא (Outbound DLP),
            בקרת גישה לפי הרשאות מינימליות וניהול יומני ביקורת. אף שאנו משקיעים
            מאמצים רבים בהגנה על המידע, אין ביכולתנו להבטיח חסינות מוחלטת מפני
            גישה בלתי מורשית.
          </p>
        </section>

        {/* Section 7: Data retention schedule */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            7. תקופות שמירת מידע
          </h2>
          <p className="mb-3">
            המידע נשמר אך ורק למשך הזמן הנדרש למטרות שלשמן נאסף או כנדרש על פי
            דין:
          </p>
          <ul className="list-disc pr-6 space-y-2">
            <li>
              <strong className="text-white">נתוני חשבון ולידים פעילים:</strong>{" "}
              למשך תקופת ההתקשרות הפעילה, או עד לקבלת בקשת מחיקה מצד בעל העסק או
              נושא המידע. עם סגירת חשבון, הנתונים יימחקו או יעברו אנונימיזציה
              תוך פרק זמן סביר (עד 30 ימים).
            </li>
            <li>
              <strong className="text-white">מסמכים חשבונאיים ונתוני עסקאות:</strong>{" "}
              נשמרים למשך 7 שנים מתום שנת המס, בהתאם לדרישות רשות המסים.
            </li>
            <li>
              <strong className="text-white">יומני אבטחה ומידע להגנה משפטית:</strong>{" "}
              נשמרים לתקופה הנדרשת לצורכי אבטחת מידע והתיישנות על פי דין, ולאחר
              מכן נמחקים באופן מאובטח.
            </li>
          </ul>
        </section>

        {/* Section 8: Strictly necessary cookies notice */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            8. עוגיות (Cookies)
          </h2>
          <p>
            האתר עושה שימוש ב<strong className="text-white">עוגיות חיוניות בלבד</strong>{" "}
            הנדרשות לתפעול התקין והמאובטח של המערכת: ניהול הפעלה והזדהות לחשבון
            (<span dir="ltr">access_token</span>) והגנת רשת ואבטחה (Cloudflare).
            האתר אינו מפעיל עוגיות פרסום, פיקסלים שיווקיים או כלי מעקב צד שלישי.
            ניתן לחסום עוגיות דרך הגדרות הדפדפן, אך חסימת עוגיות חיוניות תפגע
            באפשרות ההתחברות למערכת.
          </p>
        </section>

        {/* Section 9: Data subject rights under Amendment 13 */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            9. זכויותיך לפי חוק הגנת הפרטיות (כולל תיקון 13)
          </h2>
          <p className="mb-3">
            בהתאם לחוק הגנת הפרטיות, התשמ&quot;א-1981 (לרבות סעיפים 13 ו-14
            ותיקון 13), עומדות לך הזכויות הבאות ביחס למידע האישי שלך:
          </p>
          <ul className="list-disc pr-6 space-y-2 mb-3">
            <li>
              <strong className="text-white">זכות עיון:</strong> לעיין במידע
              האישי המוחזק אודותיך במאגרי המערכת.
            </li>
            <li>
              <strong className="text-white">זכות תיקון ומחיקה:</strong> לבקש
              תיקון של מידע שאינו נכון, שלם או מעודכן, או לבקש את מחיקתו (בכפוף
              לחובות שמירה הקבועות בדין).
            </li>
            <li>
              <strong className="text-white">זכות התנגדות לדיוור ישיר:</strong>{" "}
              לדרוש הפסקה מיידית של כל פנייה שיווקית.
            </li>
          </ul>
          <p className="mb-3">
            למימוש זכויותיך (וכן לפניות של לידים המבקשים מחיקה או עיון במידע
            שנמסר לבעל עסק המשתמש במערכת), ניתן לפנות בדוא&quot;ל אל איש הקשר
            לענייני פרטיות — שי מרדכי, בכתובת:{" "}
            <a
              href="mailto:shay.mordechai@proton.me"
              className="text-emerald-400 hover:text-emerald-300 underline"
              dir="ltr"
            >
              shay.mordechai@proton.me
            </a>
            . אנו נבחן את בקשתך ונשיב תוך 30 ימים ממועד קבלתה.
          </p>
          <p>
            אם הנך סבור כי נפגעו זכויותיך על פי חוק הגנת הפרטיות, באפשרותך
            לפנות גם לרשות להגנת הפרטיות במשרד המשפטים באתר:{" "}
            <a
              href="https://www.gov.il/he/departments/the_privacy_protection_authority"
              target="_blank"
              rel="noopener noreferrer"
              className="text-emerald-400 hover:text-emerald-300 underline"
              dir="ltr"
            >
              gov.il/he/departments/the_privacy_protection_authority
            </a>
            .
          </p>
        </section>

        {/* Section 10: Updates and jurisdiction */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            10. עדכונים במדיניות הפרטיות
          </h2>
          <p>
            אנו רשאים לעדכן מדיניות פרטיות זו מעת לעת בהתאם לשינויים בחקיקה או
            בשירות. על שינויים מהותיים תפורסם הודעה באתר (או בדוא&quot;ל ללקוחות
            רשומים) לפחות 30 ימים מראש. הנוסח המחייב הוא הנוסח המפורסם בדף זה
            בכל עת.
          </p>
        </section>
      </div>
    </div>
  );
}
