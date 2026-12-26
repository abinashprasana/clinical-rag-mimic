"""Builds core/drug_names.tsv, the drug name list behind core/drugs.py, from an
RxTerms release (US National Library of Medicine, free, no licence needed).

    python scripts/build_drug_names.py path/to/RxTerms202612.zip

Download releases from https://lhncbc.nlm.nih.gov/MOR/RxTerms. Each output
line is "name<TAB>ingredient[+ingredient...]": a generic name maps to itself
and a brand name to what it contains.
"""
import csv
import io
import re
import sys
import zipfile

OUTPUT = 'core/drug_names.tsv'
# Ingredients that are also ordinary words, foods, lab tests or gases. Naming
# one of these in an answer says nothing about a prescribed drug.
NOT_DRUG_NAMES = {
    'air', 'alcohol', 'ethanol', 'water', 'oxygen', 'nitrogen', 'helium', 'carbon dioxide', 'glucose',
    'dextrose', 'sucrose', 'fructose', 'lactose', 'sodium', 'potassium', 'calcium', 'magnesium', 'chloride',
    'phosphate', 'phosphorus', 'bicarbonate', 'iron', 'zinc', 'copper', 'iodine', 'fluoride', 'urea', 'bile',
    'cholesterol', 'protein', 'albumin', 'hemoglobin', 'fibrinogen', 'thrombin', 'plasma', 'platelets',
    'blood', 'salt', 'sugar', 'fat', 'soap', 'honey', 'milk', 'egg', 'corn', 'rice', 'wheat', 'cat', 'dog',
    'horse', 'mouse', 'sulfur', 'charcoal', 'menthol', 'camphor', 'starch', 'gelatin', 'glycerin', 'talc',
    'petrolatum', 'lanolin', 'insulin', 'thyroid', 'heme', 'creatinine', 'lactate', 'ammonia',
}
SKIP = re.compile(r'pollen|extract|allergenic|vaccine|virus|antigen|dander|mold|venom|food|preparation')


def is_ordinary_word(name):
    """True for brand names that are also everyday English ("Today", "Align"),
    which would match ordinary sentences. WordNet files real drug names under
    artifact or substance only."""
    from nltk.corpus import wordnet
    try:
        kinds = {s.lexname() for s in wordnet.synsets(name.replace(' ', '_'))}
    except LookupError:
        sys.exit('Run: python -m nltk.downloader wordnet')
    return bool(kinds - {'noun.artifact', 'noun.substance'})


def rows(archive, prefix):
    name = next(n for n in archive.namelist() if re.fullmatch(prefix + r'\d+\.txt', n))
    text = io.TextIOWrapper(archive.open(name), encoding='utf-8')
    return csv.DictReader(text, delimiter='|', quoting=csv.QUOTE_NONE)


def main(path):
    with zipfile.ZipFile(path) as archive:
        ingredients = {}
        for row in rows(archive, 'RxTermsIngredients'):
            ingredients.setdefault(row['RXCUI'], set()).add(row['INGREDIENT'].strip().lower())
        names = {}
        for row in rows(archive, 'RxTerms'):
            parts = ingredients.get(row['RXCUI'], set())
            if row['IS_RETIRED'] or row['SUPPRESS_FOR'] or not parts or any(SKIP.search(p) for p in parts):
                continue
            for part in parts:
                if len(part) > 3 and part not in NOT_DRUG_NAMES and re.fullmatch(r"[a-z][a-z' -]+", part):
                    names[part] = {part}
            brand = row['BRAND_NAME'].strip().lower()
            if len(brand) > 4 and re.fullmatch(r"[a-z][a-z' -]+", brand) and len(parts) <= 3\
                    and not is_ordinary_word(brand):
                names.setdefault(brand, parts)
    with open(OUTPUT, 'w', encoding='utf-8', newline='\n') as f:
        f.writelines(f"{name}\t{'+'.join(sorted(names[name]))}\n" for name in sorted(names))
    print(f'Wrote {OUTPUT}: {len(names)} names.')


if __name__ == '__main__':
    main(sys.argv[1])
