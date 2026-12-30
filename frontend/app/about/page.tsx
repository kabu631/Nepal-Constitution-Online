import type { Metadata } from "next";
import { PageHead, SideLinks, WithSidebar } from "@/components/page-head";
import { t } from "@/lib/i18n";
import { getLang, load } from "@/lib/server";
import { STATIC } from "@/lib/site";
import type { Lang, Source } from "@/lib/types";

export const generateMetadata = async (): Promise<Metadata> => ({ title: t("navAbout", await getLang()) });

const TEXT: Record<Lang, [string, string[]][]> = {
  en: [
    ["What is the legal text", ["The Nepali text is the legal reference. The English text is the Law Commission's translation and is shown to help you read, not to replace the Nepali.",
      "The wording shown here is extracted from the official PDFs and stored unchanged. AI is never used to write, correct or translate it. Misprints in the official documents are kept as they are."]],
    ["How the two languages are matched", ["Clauses are paired by their position and number, then checked by a program that compares meaning and figures. The match is automatic. Where the two documents differ, the page says so.",
      "In a few places the documents really do differ. Article 286(5) is worded differently in Nepali and English, and some clauses of Articles 242 and 250 and the Preamble are divided differently."]],
    ["What AI is used for", ["AI is used only to find provisions: it helps match your question to the right place in the Constitution. What you then read is the official text.",
      "No AI-written summary, explanation or definition is shown unless a person has approved it. The headings that group the 35 Parts on the home page are ours, not the Constitution's."]],
    ["Limits", ["This site covers the Constitution only, not Acts, regulations or court decisions. It is not a government website and does not give legal advice.",
      "The documents are those published by the Law Commission on the dates below. A later amendment will not appear until the new document is added."]],
    ["Privacy", ["You can use everything without an account. Bookmarks and quiz results are then stored under a random number kept in your browser. Questions are logged without your name or address so that failures can be studied; do not type personal details into them.",
      "If you create an account, we store your name, email address, bookmarks and quiz results. The password and the codes are stored only in scrambled form. The address is given only to the mail service that delivers the code. One cookie keeps you signed in for 30 days; there are no advertising or tracking cookies.",
      "You can delete the account at any time from the account page. Your name, number, bookmarks and results are then erased at once; a backup copy made earlier may keep them until that backup is deleted."]],
  ],
  ne: [
    ["कानूनी पाठ कुन हो", ["नेपाली पाठ नै कानूनी आधार हो। अङ्ग्रेजी पाठ कानून आयोगको अनुवाद हो; यो पढ्न सजिलो होस् भनेर राखिएको हो, नेपालीको सट्टा होइन।",
      "यहाँ देखाइएको पाठ आधिकारिक पीडीएफबाट निकालेर जस्ताको तस्तै राखिएको छ। यसलाई लेख्न, सच्याउन वा अनुवाद गर्न एआई प्रयोग गरिएको छैन। आधिकारिक दस्तावेजका छपाइ त्रुटि पनि यथावत् छन्।"]],
    ["दुई भाषाको मिलान कसरी गरिन्छ", ["खण्डहरू क्रम र नम्बरका आधारमा जोडिन्छन्, अनि अर्थ र अङ्क तुलना गर्ने प्रोग्रामले जाँच्छ। मिलान स्वचालित हो। दुई दस्तावेज फरक भएको ठाउँमा पृष्ठमै जनाइन्छ।",
      "केही ठाउँमा दस्तावेज साँच्चै फरक छन्। धारा २८६(५) को नेपाली र अङ्ग्रेजी पाठ फरक छ, र धारा २४२, २५० तथा प्रस्तावनाका केही खण्ड फरक तरिकाले छुट्याइएका छन्।"]],
    ["एआई केका लागि प्रयोग हुन्छ", ["एआई व्यवस्था खोज्न मात्र प्रयोग हुन्छ: यसले तपाईंको प्रश्नलाई संविधानको सही ठाउँसँग मिलाउन सघाउँछ। त्यसपछि तपाईंले पढ्ने पाठ आधिकारिक पाठ नै हो।",
      "एआईले लेखेको सारांश, व्याख्या वा परिभाषा मानिसले स्वीकृत नगरेसम्म देखाइँदैन। गृहपृष्ठमा ३५ भागलाई समूहमा राख्ने शीर्षक हाम्रा हुन्, संविधानका होइनन्।"]],
    ["सीमा", ["यस वेबसाइटमा संविधान मात्र छ; ऐन, नियम वा अदालतका फैसला छैनन्। यो सरकारी वेबसाइट होइन र कानूनी सल्लाह दिँदैन।",
      "तलका मितिमा कानून आयोगले प्रकाशित गरेका दस्तावेज प्रयोग भएका छन्। पछिल्लो संशोधन नयाँ दस्तावेज थपेपछि मात्र देखिन्छ।"]],
    ["गोपनीयता", ["खाता नभए पनि सबै प्रयोग गर्न सकिन्छ। त्यस अवस्थामा पुस्तकचिह्न र अभ्यासको नतिजा तपाईंको ब्राउजरमा रहेको एउटा अनियमित नम्बरसँग जोडिन्छ। त्रुटि सुधार्न प्रश्नहरू नाम वा ठेगाना बिना राखिन्छन्; प्रश्नमा व्यक्तिगत विवरण नलेख्नुहोस्।",
      "खाता खोलेमा तपाईंको नाम, इमेल ठेगाना, पुस्तकचिह्न र अभ्यासको नतिजा राखिन्छ। पासवर्ड र कोड पढ्न नमिल्ने रूपमा मात्र राखिन्छन्। इमेल ठेगाना कोड पुर्‍याउने इमेल सेवालाई मात्र दिइन्छ। एउटा कुकीले ३० दिनसम्म लगइन राख्छ; विज्ञापन वा पछ्याउने कुकी छैनन्।",
      "खाता पृष्ठबाट जुनसुकै बेला खाता मेटाउन सकिन्छ। नाम, नम्बर, पुस्तकचिह्न र नतिजा तुरुन्तै मेटिन्छन्; पहिले बनाइएको ब्याकअपमा भने त्यो ब्याकअप नमेटिएसम्म रहन सक्छ।"]],
  ],
};

/** The copy without a server has no model and stores nothing outside the reader's browser. */
const ON_STATIC: Record<Lang, Record<number, [string, string[]]>> = {
  en: {
    2: ["What AI is used for", ["No AI runs on this copy of the site. Search matches words and spellings, so try another word if nothing fits.",
      "No AI-written summary, explanation or definition is shown unless a person has approved it. The headings that group the 35 Parts on the home page are ours, not the Constitution's."]],
    4: ["Privacy", ["There are no accounts here. Bookmarks, quiz results and recently read articles stay in this browser and are not sent to us; clearing the browser's data erases them.",
      "The pages are served by GitHub, which may record visitors' internet addresses under its own privacy policy. There are no advertising or tracking cookies; one cookie remembers dark mode."]],
  },
  ne: {
    2: ["एआई केका लागि प्रयोग हुन्छ", ["यस संस्करणमा एआई चल्दैन। खोजीले शब्द र हिज्जे मिलाएर खोज्छ; केही नभेटिए अर्को शब्द प्रयोग गर्नुहोस्।",
      "एआईले लेखेको सारांश, व्याख्या वा परिभाषा मानिसले स्वीकृत नगरेसम्म देखाइँदैन। गृहपृष्ठमा ३५ भागलाई समूहमा राख्ने शीर्षक हाम्रा हुन्, संविधानका होइनन्।"]],
    4: ["गोपनीयता", ["यहाँ खाता छैन। पुस्तकचिह्न, अभ्यासको नतिजा र भर्खरै पढिएका धारा यही ब्राउजरमा मात्र रहन्छन्, हामीलाई पठाइँदैनन्। ब्राउजरको डेटा मेटाए ती पनि मेटिन्छन्।",
      "पृष्ठहरू गिटहब (GitHub) ले उपलब्ध गराउँछ; उसले आफ्नो गोपनीयता नीतिअनुसार प्रयोगकर्ताको इन्टरनेट ठेगाना राख्न सक्छ। विज्ञापन वा पछ्याउने कुकी छैनन्; एउटा कुकीले गाढा मोड सम्झन्छ।"]],
  },
};
const text = (lang: Lang) => TEXT[lang].map((x, i) => (STATIC && ON_STATIC[lang][i]) || x);

const PRIVACY = TEXT.en.length - 1; // linked from the sign-up form

export default async function Page() {
  const [lang, sources] = await Promise.all([getLang(), load<Record<Lang, Source>>("/sources")]);
  return (
    <>
      <PageHead title={t("navAbout", lang)} />
      <WithSidebar phone={false} side={<SideLinks title={t("onThisPage", lang)} items={[...text(lang).map(([h], i) => ({ href: i === PRIVACY ? "#privacy" : `#s${i}`, label: h })), { href: "#documents", label: lang === "ne" ? "प्रयोग गरिएका दस्तावेज" : "Documents used" }]} />}>
      <div className="max-w-[46rem]">
      {text(lang).map(([h, ps], i) => <section key={h} id={i === PRIVACY ? "privacy" : `s${i}`} className="mb-9 scroll-mt-24"><h2 className="title mb-2">{h}</h2>{ps.map((p) => <p key={p} className="mb-3">{p}</p>)}</section>)}
      <section id="documents" className="scroll-mt-24">
        <h2 className="title mb-2">{lang === "ne" ? "प्रयोग गरिएका दस्तावेज" : "Documents used"}</h2>
        {(["ne", "en"] as const).map((g) => {
          const s = sources[g];
          return (
            <div key={g} className="border-t py-5">
              <h3 className="font-medium">{s.label}</h3>
              <p className="text-sm text-muted-foreground" lang="en">{s.amendment_status}</p>
              <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 text-sm">
                <dt className="text-muted-foreground">{lang === "ne" ? "प्राप्त मिति" : "Retrieved"}</dt><dd>{s.retrieved_on}</dd>
                <dt className="text-muted-foreground">SHA-256</dt><dd className="font-mono text-xs leading-6 break-all">{s.sha256}</dd>
              </dl>
              <a href={s.source_url} target="_blank" rel="noreferrer" className="link mt-1 inline-block text-sm">{t("officialDoc", lang)}</a>
            </div>
          );
        })}
      </section>
      </div>
      </WithSidebar>
    </>
  );
}
