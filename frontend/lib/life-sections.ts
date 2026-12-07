import type { Topic } from "./contracts";

export type LifeTopic = Exclude<Topic, "auto" | "basic_rights">;

export const FAQ_SOURCES = {
  consumer: { title: "Consumer Protection Act, 2019", url: "https://consumeraffairs.gov.in/public/upload/files/CP%20Act%202019_1732700731.pdf", scope: "Central Act; eligibility and procedural conditions apply." },
  nch: { title: "National Consumer Helpline · consumer rights", url: "https://www.consumerhelpline.gov.in/public/knowledgebasedetails/Consumer%20Protection%20Act%202019", scope: "Department of Consumer Affairs guidance." },
  nchHelp: { title: "National Consumer Helpline · help and grievances", url: "https://www.consumerhelpline.gov.in/public/about", scope: "Grievance assistance is distinct from a Consumer Commission order." },
  motor: { title: "Motor Vehicles Act, 1988", url: "https://www.indiacode.nic.in/bitstream/123456789/1798/1/eng.pdf", scope: "Read the applicable amended provision and any relevant rules." },
  helmet: { title: "MoRTH · Motor Vehicles Amendment Act, 2019, section 44", url: "https://morth.gov.in/sites/default/files/notifications_document/Motor%20Vehicle%20Amendment%20Act%2C%202019-%20English.pdf#page=17", scope: "Helmet provision; statutory exceptions and separate child-safety rules matter." },
  digitalDocs: { title: "MoRTH · recognition of electronic vehicle documents", url: "https://www.pib.gov.in/PressReleasePage.aspx?PRID=1595070&lang=2&reg=3", scope: "Official guidance about rule 139 and recognised electronic documents." },
  challan: { title: "Official eChallan service", url: "https://echallan.parivahan.gov.in/", scope: "Ministry of Road Transport and Highways service." },
  samaritan: { title: "MoRTH · Good Samaritan Rules, 2020", url: "https://morth.gov.in/sites/default/files/notifications_document/GSR%20594%28E%29%2029th%20September%202020%20Good%20Samaritan_0.pdf", scope: "Protections concern qualifying voluntary bystanders; drivers have separate duties." },
  tenancy: { title: "MoHUA · Model Tenancy Act, 2021", url: "https://www.mohua.gov.in/upload/uploadfiles/files/Model-Tenancy-Act-English-02_06_2021.pdf", scope: "A model for state/UT adoption, not a uniform nationwide tenancy law." },
  tenancyScope: { title: "MoHUA · state and UT tenancy-law scope", url: "https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=1779681&lang=1&reg=3", scope: "Applicable state/UT law must be checked; model provisions are not automatically binding everywhere." },
  posh: { title: "Sexual Harassment of Women at Workplace Act · sections 6 and 9", url: "https://www.indiacode.nic.in/indiacode/bitstream/123456789/2104/1/A2013-14.pdf", scope: "For an aggrieved woman alleging workplace sexual harassment; route and timing conditions apply." },
  shebox: { title: "Ministry of Women and Child Development · workplace protections", url: "https://www.pib.gov.in/PressNoteDetails.aspx?ModuleId=3&NoteId=157323&id=157323&lang=1&reg=3", scope: "Government overview of the Act and SHe-Box." },
  domestic: { title: "Protection of Women from Domestic Violence Act · sections 3 and 17", url: "https://www.indiacode.nic.in/indiacode/bitstream/123456789/2021/5/A2005-43.pdf", scope: "Statutory definitions, domestic relationship and other eligibility conditions matter." },
  pocso: { title: "POCSO Act · sections 2 and 19", url: "https://www.ncpcr.gov.in/public/viewPdf/17829716116a45fcdbe84e2_1764750002692ff2b28d2b7_pocso-act.pdf", scope: "Child protection applies to persons under 18; statutory reporting procedures apply." },
  cert: { title: "CERT-In · cyber safety dos and don’ts", url: "https://cert-in.org.in/PDF/Dos_and_Donts.pdf", scope: "Practical cyber-security guidance, not a guarantee of recovery or security." },
  cyberReport: { title: "Ministry of Home Affairs · cybercrime reporting", url: "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2226441&lang=1&reg=1", scope: "Official information on the National Cybercrime Reporting Portal and 1930." },
  rbi: { title: "Reserve Bank of India · precautions against financial fraud", url: "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=57244", scope: "Use official bank contacts and report suspected fraud promptly." },
  cyberFaq: { title: "National Cybercrime Reporting Portal · FAQs", url: "https://www.cybercrime.gov.in/webform/FAQ.aspx", scope: "Reporting requirements depend on complaint type; anonymity is not universal." },
  bnss: { title: "Bharatiya Nagarik Suraksha Sanhita, 2023", url: "https://www.indiacode.nic.in/bitstream/123456789/21544/1/the_bharatiya_nagarik_suraksha_sanhita%2C_2023.pdf", scope: "Applicable procedure, commencement and transition conditions must be considered." },
  legalAid: { title: "NALSA · free legal aid and eligibility", url: "https://nalsa.gov.in/legal-aid/", scope: "Eligibility and case assessment apply; income criteria can vary." },
} as const;

export type SourceId = keyof typeof FAQ_SOURCES;
export type QuickAnswer = {
  id: string;
  question: string;
  answer: readonly string[];
  sources: readonly SourceId[];
  note?: string;
};
export type LifeSection = {
  id: LifeTopic;
  label: string;
  shortLabel: string;
  icon: string;
  description: string;
  accent: string;
  scope: string;
  questions: readonly QuickAnswer[];
};

export const FAQ_SOURCE_CHECKED = "2026-12-07";

export const LIFE_SECTIONS: readonly LifeSection[] = [
  {
    id: "consumer", label: "Shopping & Services", shortLabel: "Shopping", icon: "bag", accent: "#8b602f",
    description: "Purchases, refunds and the promises businesses make.", scope: "Purchase purpose, evidence and statutory conditions affect consumer remedies.",
    questions: [
      { id: "defective-goods", question: "Can I ask for a refund for a defective product?", answer: ["A Consumer Commission can order repair, replacement or refund when the defect is established. A refund is a possible remedy, not an automatic outcome."], sources: ["consumer"] },
      { id: "online-purchase", question: "Do consumer rights apply to online shopping?", answer: ["The Act includes online purchases. Coverage still depends on the consumer definition and purchase purpose; resale and commercial-purpose exclusions have qualifications."], sources: ["nch"] },
      { id: "purchase-records", question: "What should I keep when raising a complaint?", answer: ["Keep purchase and payment records, warranty terms, messages and a clear account of the problem. State what resolution you are asking for."], sources: ["nchHelp", "nch"] },
      { id: "consumer-help", question: "Where can I get help with a seller dispute?", answer: ["The National Consumer Helpline offers grievance assistance through its official portal and 1915. Assistance through the helpline is different from a binding Consumer Commission order."], sources: ["nchHelp"] },
      { id: "consumer-lawyer", question: "Do I need a lawyer to file a consumer complaint?", answer: ["A consumer can present their own complaint; engaging an advocate is not compulsory. The complaint still needs the required particulars and supporting documents."], sources: ["nch"] },
      { id: "consumer-deadline", question: "Is there a time limit for a consumer complaint?", answer: ["Section 69 generally provides two years from the cause of action. A delayed complaint may be admitted for sufficient cause, with reasons recorded; do not assume an extension."], sources: ["consumer"] },
    ],
  },
  {
    id: "motor_traffic", label: "Roads & Travel", shortLabel: "Roads & travel", icon: "road", accent: "#4f706d",
    description: "Driving documents, safer journeys and roadside situations.", scope: "Vehicle class, location, applicable rules and statutory exceptions matter.",
    questions: [
      { id: "digital-driving-documents", question: "Can I show driving documents on my phone?", answer: ["Recognised documents in DigiLocker or mParivahan are accepted under the electronic-document framework. An ordinary photograph is not the same as an authenticated electronic record."], sources: ["digitalDocs"] },
      { id: "pillion-helmet", question: "Does a motorcycle passenger need a helmet?", answer: ["Section 129 covers drivers and passengers above four years in public places. It includes a turban-wearing Sikh exception; separate rules concern younger children and helmet standards."], sources: ["helmet"] },
      { id: "driving-licence", question: "Can I drive with any type of driving licence?", answer: ["The licence must authorise the relevant vehicle class. Public-road driving is subject to licensing requirements; learner driving also has specific conditions."], sources: ["motor"] },
      { id: "third-party-insurance", question: "Is third-party motor insurance required?", answer: ["Section 146 generally requires third-party insurance for using a motor vehicle in a public place, subject to statutory exceptions. It is not the same as comprehensive cover."], sources: ["motor"] },
      { id: "verify-challan", question: "How can I check whether a traffic challan is genuine?", answer: ["Use the official eChallan service or the relevant state's official service. Navigate there yourself rather than paying through an unsolicited message link."], sources: ["challan", "cert"] },
      { id: "help-road-victim", question: "Can I help a road-crash victim without being harassed?", answer: ["Good Samaritan rules protect qualifying voluntary bystanders and address respectful treatment, identity disclosure and witness examination. These protections do not remove a driver's separate duties after a crash."], sources: ["samaritan"] },
    ],
  },
  {
    id: "rental", label: "Home & Renting", shortLabel: "Home & renting", icon: "home", accent: "#927552",
    description: "Agreements, deposits and the everyday details of renting.", scope: "Tenancy law varies by state/UT. The Model Tenancy Act is a model for adoption, not a rule that automatically applies everywhere.",
    questions: [
      { id: "rental-agreement", question: "What should I check before signing a rental agreement?", answer: ["Check the rent, deposit, term, notice, repairs and access arrangements. Keep a signed copy and confirm applicable state/UT requirements before relying on a template."], sources: ["tenancy", "tenancyScope"] },
      { id: "rental-deposit", question: "Is the security-deposit limit the same everywhere?", answer: ["Do not assume one national cap. Check the applicable state/UT law and agreement; the Model Tenancy Act's provisions are not automatically binding throughout India."], sources: ["tenancyScope"] },
      { id: "rental-increase", question: "Can my landlord increase the rent whenever they want?", answer: ["Check your agreement's increase clause and the applicable state/UT law. Ask for the proposed change in writing; there is no safe universal answer based only on the Model Tenancy Act."], sources: ["tenancyScope"] },
      { id: "rent-records", question: "What records should I keep when paying rent?", answer: ["Keep receipts, bank confirmations and deposit records with your agreement. Ask for a receipt when paying; the exact legal duties depend on the applicable tenancy law."], sources: ["tenancy"] },
      { id: "rental-repairs", question: "Who is responsible for repairs in a rented home?", answer: ["Check the repair responsibilities in your agreement and local law. Record the problem and your communications; do not assume you can deduct repair costs from rent."], sources: ["tenancy"] },
      { id: "rental-notice", question: "How much notice should I give before moving out?", answer: ["Check the tenancy term, notice clause and applicable law. Keep a copy and proof of your notice; a notice period quoted for another state or agreement may not apply."], sources: ["tenancyScope", "tenancy"] },
    ],
  },
  {
    id: "women_safety", label: "Women's Safety & Rights", shortLabel: "Safety & rights", icon: "heart-shield", accent: "#98616e",
    description: "Workplace dignity, safety at home and protecting children.", scope: "Workplace and domestic-violence protections have specific eligibility conditions. Child protection is relevant to children of every gender.",
    questions: [
      { id: "workplace-complaint", question: "Where can I complain about workplace sexual harassment?", answer: ["An aggrieved woman can approach the Internal Committee or the appropriate Local Committee. The Local Committee handles establishments with fewer than ten workers and complaints against the employer."], sources: ["posh", "shebox"] },
      { id: "workplace-time-limit", question: "How soon should a workplace complaint be made?", answer: ["Section 9 normally allows three months from the incident, or the last incident in a series. A further extension up to three months requires circumstances preventing filing and recorded reasons."], sources: ["posh"] },
      { id: "abuse-not-physical", question: "Does domestic abuse have to be physical?", answer: ["No. The Act includes sexual, verbal, emotional and economic abuse, with statutory definitions and conditions. Whether a situation qualifies depends on the facts and domestic relationship."], sources: ["domestic"] },
      { id: "shared-household", question: "Can being denied ownership mean I have no residence protection?", answer: ["Section 17 provides a woman in a domestic relationship rights concerning residence in a shared household. It does not decide ownership or guarantee a particular court order."], sources: ["domestic"] },
      { id: "report-child-abuse", question: "Who should receive a report of child sexual abuse?", answer: ["POCSO section 19 directs a person with knowledge or apprehension of an offence to inform the Special Juvenile Police Unit or local police. Do not share identifying details publicly."], sources: ["pocso"] },
      { id: "pocso-all-children", question: "Does POCSO protect only girls?", answer: ["No. POCSO defines a child as any person below eighteen. Its child-protection framework is not limited to girls."], sources: ["pocso"] },
    ],
  },
  {
    id: "cyber_digital", label: "Cyber & Digital Life", shortLabel: "Digital life", icon: "digital", accent: "#696d98",
    description: "Online scams, account security and reporting cybercrime.", scope: "These are general security and reporting steps, not a promise of recovery or anonymity.",
    questions: [
      { id: "otp-scam", question: "Should I share an OTP or PIN with someone claiming to help?", answer: ["Do not share passwords, OTPs or payment PINs. Verify a request through the provider's official app or website, using contact details you obtained independently."], sources: ["cert"] },
      { id: "financial-cyberfraud", question: "Where should I report an online financial scam?", answer: ["Report promptly through 1930 or the National Cybercrime Reporting Portal. Contact your bank or payment provider through its official channel as well; action does not guarantee recovery."], sources: ["cyberReport", "rbi"] },
      { id: "suspicious-link", question: "What if a message asks me to open a suspicious link?", answer: ["Avoid the link and unexpected downloads. Open the organisation's official site yourself to check the request; urgent threats and prizes are reasons to pause and verify."], sources: ["cert"] },
      { id: "account-access", question: "What should I do if I suspect my account is compromised?", answer: ["Use a trusted device to change the password through the official service, enable available multifactor authentication and follow its recovery process. Never give recovery codes to a stranger."], sources: ["cert"] },
      { id: "cyber-evidence", question: "What information helps when reporting cybercrime?", answer: ["Keep relevant messages, URLs, dates and transaction references for the official complaint. Requirements vary by complaint type. Do not post passwords or full account details publicly."], sources: ["cyberFaq"] },
      { id: "recovery-guarantee", question: "Does reporting a scam guarantee my money will return?", answer: ["We cannot promise recovery. Reporting helps the authorities and financial institutions respond; keep the complaint acknowledgement and follow official updates. Use contact details from your bank's official website."], sources: ["cyberReport", "rbi"] },
    ],
  },
  {
    id: "criminal", label: "Rights & Police", shortLabel: "Rights & police", icon: "scales", accent: "#58745a",
    description: "Reporting concerns, understanding procedure and finding help.", scope: "The type of offence, document and procedure matters. These summaries do not determine an individual case.",
    questions: [
      { id: "police-refusal", question: "What if police refuse to record my complaint?", answer: ["For information about a cognizable offence, BNSS section 173(4) provides an escalation route in writing and by post to the Superintendent of Police. A Magistrate route also exists, with procedural requirements."], sources: ["bnss"] },
      { id: "different-police-station", question: "Must I report a cognizable offence only where it happened?", answer: ["BNSS section 173 allows information to the officer in charge of a police station irrespective of where the offence occurred. Do not confuse this with every online complaint being an e-FIR."], sources: ["bnss"] },
      { id: "sign-police-statement", question: "Should I sign every statement recorded by police?", answer: ["Different documents have different rules. BNSS section 181 concerns unsigned investigation statements; section 173 requires signatures for the information it records. Identify the document before assuming either rule applies."], sources: ["bnss"] },
      { id: "free-legal-aid", question: "Who can apply for free legal aid?", answer: ["Women, children and several other categories qualify to apply under the Legal Services Authorities Act. Eligibility and case assessment apply; income-based thresholds vary. NALSA explains the criteria."], sources: ["legalAid"] },
      { id: "apply-legal-aid", question: "Where can I ask for legal-aid assistance?", answer: ["Approach the appropriate Legal Services Authority or use NALSA's official application service. The district authority can explain the application process and relevant eligibility information."], sources: ["legalAid"] },
      { id: "arrest-contact", question: "Can an arrested person contact family and meet a lawyer?", answer: ["BNSS section 48 addresses informing a nominated relative, friend or other person about the arrest and custody location. Section 38 provides access to an advocate during interrogation, though not throughout it."], sources: ["bnss"] },
    ],
  },
];

export const GENERAL_LOADING_TIPS: readonly QuickAnswer[] = [
  LIFE_SECTIONS[5].questions[3],
  LIFE_SECTIONS[4].questions[0],
  LIFE_SECTIONS[0].questions[2],
];

export function sectionFor(topic: Topic): LifeSection | undefined {
  return LIFE_SECTIONS.find((section) => section.id === (topic === "basic_rights" ? "criminal" : topic));
}
