// Everyday meanings for words in an answer. A fixed list, so nothing is made
// up, and it explains words only: it never says what to do about them.
// Abbreviations follow the NHS and MedlinePlus lists:
// https://www.nhs.uk/nhs-app/help/abbreviations-commonly-found-in-medical-records
// https://medlineplus.gov/appendixb.html
(() => {
    // Capitals matter for these.
    const SHORT = {
        PO: "by mouth", BID: "twice a day", TID: "three times a day", PRN: "as needed", IV: "into a vein",
        mEq: "a unit used for salts such as potassium", mcg: "micrograms, a very small weight",
        COPD: "a long-term lung disease that makes it hard to breathe", NSAIDs: "painkillers such as ibuprofen",
        NSAID: "a painkiller such as ibuprofen", BP: "blood pressure", HR: "heart rate", RR: "breaths a minute",
        WBC: "white blood cells, which fight infection", BNP: "a blood test that rises when the heart is under strain",
        INR: "how long blood takes to clot", EKG: "a tracing of the heart's rhythm", TSH: "a blood test of the thyroid gland",
        UTI: "an infection of the bladder or kidneys",
    };
    // Longer names come before the shorter ones inside them.
    const WORDS = {
        "atrial fibrillation": "an irregular heartbeat", "rapid ventricular response": "the heart beating too fast",
        "heart failure": "the heart doesn't pump blood as well as it should",
        "ejection fraction": "how much of its blood the heart pumps out with each beat",
        "chronic kidney disease": "long-term kidney damage", "diabetic ketoacidosis": "a dangerous build-up of acids in the blood",
        "hemoglobin A1c": "average blood sugar over about three months", "hemoglobin": "the part of blood that carries oxygen",
        "oxygen saturation": "how much oxygen the blood is carrying", "femoral neck fracture": "a broken hip",
        "hemiarthroplasty": "an operation that replaces half of the hip joint", "osteoporosis": "weak bones that break easily",
        "hypertension": "high blood pressure", "hyperlipidemia": "too much fat, such as cholesterol, in the blood",
        "anticoagulation": "treatment to prevent blood clots", "anticoagulant": "a medicine that helps prevent blood clots",
        "dyspnea": "shortness of breath", "orthopnea": "trouble breathing when lying flat", "edema": "swelling from extra fluid",
        "pleural effusions": "fluid around the lungs", "infiltrate": "a cloudy patch on a lung x-ray",
        "consolidation": "part of the lung filled with fluid", "diuresis": "getting rid of extra fluid by passing more urine",
        "euvolemic": "with a normal amount of body fluid", "cellulitis": "an infection of the deeper skin",
        "erythema": "redness of the skin", "melena": "black, tarry stools caused by bleeding", "gastric ulcer": "a sore in the stomach lining",
        "endoscopy": "a look inside with a thin camera", "hemostasis": "the bleeding stopped", "delirium": "sudden confusion",
        "exacerbation": "a flare-up", "afebrile": "without a fever", "ambulating": "walking", "hypoxic": "short of oxygen",
        "subcutaneous": "injected under the skin", "nebulized": "breathed in as a mist", "polyuria": "passing a lot of urine",
        "polydipsia": "being very thirsty", "lower extremity": "leg", "osteoarthritis": "worn, painful joints",
        "community acquired pneumonia": "a lung infection caught outside hospital",
    };
    const escape = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const pattern = (words, flags) => new RegExp(`(?<![\\w-])(?:${Object.keys(words).sort((a, b) => b.length - a.length).map(escape).join("|")})(?![\\w-])`, flags);
    const short = pattern(SHORT, "g"), long = pattern(WORDS, "gi");
    const known = new Map(Object.entries(WORDS).map(([word, means]) => [word.toLowerCase(), means]));

    // [word, meaning] for each word that needs one, in the order they come up.
    window.plainWords = (text, most = 5) => {
        const found = [...text.matchAll(short)].map((m) => [m.index, m[0], SHORT[m[0]]])
            .concat([...text.matchAll(long)].map((m) => [m.index, m[0].toLowerCase() === "hemoglobin a1c" ? "Hemoglobin A1c" : m[0].toLowerCase(), known.get(m[0].toLowerCase())]))
            .sort((a, b) => a[0] - b[0]);
        return [...new Map(found.map(([, word, means]) => [word, means]))].slice(0, most);
    };
})();
