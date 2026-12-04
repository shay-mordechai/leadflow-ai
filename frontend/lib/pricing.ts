const FREE_MESSAGE_LIMIT = 10;
const PRO_MESSAGE_LIMIT = 2000;
const PRO_MONTHLY_PRICE_NIS = 499;
const FREE_QUOTAS = {
  preCallBriefsPerMonth: 3,
  callAnalysesPerMonth: 2,
};
const PRO_QUOTAS = {
  preCallBriefsPerMonth: null,
  callAnalysesPerMonth: null,
};

export const FREE_PLAN = {
  id: "FREE",
  name: "התנסות / Sandbox",
  monthlyPriceNis: 0,
  priceLabel: "חינם",
  messagesPerMonth: FREE_MESSAGE_LIMIT,
  quotas: FREE_QUOTAS,
  entitlements: {
    call_analysis: true,
    lead_warming: false,
    pre_call_brief: true,
    marketing_advisor: "teaser",
    channels: {
      whatsapp_embedded_signup: false,
      whatsapp_coexistence: false,
      whatsapp_flows: false,
      missed_call_whatsapp_back: false,
      instagram_messenger: false,
      facebook_messenger: false,
      meta_capi: false,
      team_shared_inbox: false,
    },
  },
  features: [
    `${FREE_MESSAGE_LIMIT} הודעות Sandbox לבדיקת הסוכן`,
    "הקמת פרופיל העסק ומאגר ידע",
    "סימולטור שיחות מובנה",
    `${FREE_QUOTAS.preCallBriefsPerMonth} תקצירי שיחה לפני פגישה בחודש`,
    `${FREE_QUOTAS.callAnalysesPerMonth} ניתוחי שיחה בחודש`,
    "טעימה מיועץ השיווק",
  ],
} as const;

export const PRO_PLAN = {
  id: "PRO",
  name: "PRO",
  monthlyPriceNis: PRO_MONTHLY_PRICE_NIS,
  priceLabel: `${PRO_MONTHLY_PRICE_NIS} ₪`,
  messagesPerMonth: PRO_MESSAGE_LIMIT,
  quotas: PRO_QUOTAS,
  entitlements: {
    call_analysis: true,
    lead_warming: true,
    pre_call_brief: true,
    marketing_advisor: "full",
    channels: {
      whatsapp_embedded_signup: true,
      whatsapp_coexistence: true,
      whatsapp_flows: true,
      missed_call_whatsapp_back: true,
      instagram_messenger: true,
      facebook_messenger: true,
      meta_capi: true,
      team_shared_inbox: true,
    },
  },
  features: [
    `${PRO_MESSAGE_LIMIT.toLocaleString("en-US")} הודעות AI אוטומטיות בחודש`,
    "חיבור Meta בקליק ו־WhatsApp Business Coexistence",
    "WhatsApp Flows ותיאום פגישות בתשובות מהירות",
    "WhatsApp-Back אוטומטי לשיחות שלא נענו",
    "הודעות Instagram ו־Facebook עם החזרות המרה ל־Meta CAPI",
    "תיבת צוות משותפת, חלוקה בסבב והתראות SLA",
    "חימום לידים אוטומטי",
    "ניתוחי שיחות ותקצירי פגישה ללא הגבלה",
    "יועץ שיווק מלא",
  ],
} as const;
