// UI-only typing convenience for common Indian brands and generic medicines.
// NOT a source of truth for brand-to-generic mapping (that belongs to the backend).
// Can later be replaced by a live lookup.

const RAW_SUGGESTIONS: string[] = [
  // Indian brands, pain / fever / cold
  "Dolo",
  "Crocin",
  "Calpol",
  "Combiflam",
  "Brufen",
  "Voveran",
  "Zerodol",
  "Disprin",
  "Ecosprin",
  "Sinarest",
  "Okacet",
  "Cetzine",
  "Allegra",
  "Montair",

  // Antibiotics / anti-infectives
  "Augmentin",
  "Azithral",
  "Taxim-O",
  "Cifran",
  "Ciplox",
  "Metrogyl",
  "Mox",

  // Stomach / acidity
  "Pan",
  "Pantocid",
  "Omez",
  "Rantac",
  "Razo",
  "Nexpro",

  // Diabetes
  "Glycomet",
  "Glimestar",
  "Janumet",

  // Heart, BP, cholesterol, blood thinners
  "Telma",
  "Amlokind",
  "Stamlo",
  "Losar",
  "Concor",
  "Metolar",
  "Atorva",
  "Rosuvas",
  "Warf",
  "Clopilet",
  "Deplatt",

  // Thyroid, vitamins, respiratory
  "Thyronorm",
  "Eltroxin",
  "Shelcal",
  "Becosules",
  "Limcee",
  "Asthalin",
  "Levolin",

  // Generic names
  "paracetamol",
  "ibuprofen",
  "aspirin",
  "diclofenac",
  "naproxen",
  "tramadol",
  "amoxicillin",
  "azithromycin",
  "ciprofloxacin",
  "metronidazole",
  "pantoprazole",
  "omeprazole",
  "ranitidine",
  "metformin",
  "glimepiride",
  "amlodipine",
  "telmisartan",
  "losartan",
  "atenolol",
  "metoprolol",
  "atorvastatin",
  "rosuvastatin",
  "warfarin",
  "clopidogrel",
  "rivaroxaban",
  "apixaban",
  "levothyroxine",
  "cetirizine",
  "fexofenadine",
  "montelukast",
  "salbutamol",
  "prednisolone",
  "fluoxetine",
  "sertraline",
  "alprazolam",
  "gabapentin",
  "furosemide",
  "spironolactone",
  "digoxin",
  "amiodarone",
  "sildenafil",
];

function deduplicateCaseInsensitive(items: string[]): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const item of items) {
    const key = item.trim().toLowerCase();
    if (!key || seen.has(key)) continue;
    seen.add(key);
    result.push(item.trim());
  }
  return result;
}

export const SUGGESTIONS: string[] = deduplicateCaseInsensitive(RAW_SUGGESTIONS);
