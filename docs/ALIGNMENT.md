# From the official PDFs to aligned provisions

## Sources

`data/source_documents/manifest.json` lists the two files used, both published by the Nepal Law Commission, with address, retrieval date, amendment status and SHA-256. `scripts/fetch_sources.py` downloads them and refuses a file whose hash differs. The PDFs are not kept in the repository because their redistribution terms are not stated.

If the site is down, download the files by hand from the addresses in the manifest and save them under the names given there.

## Reading the Nepali PDF

The Nepali file *looks* right but its text layer is broken: the character map embedded for the Kalimati font sends many glyphs to the wrong characters, so copying or extracting text gives corrupted Nepali. Ordinary extraction would have stored wrong legal text without any error.

Instead, `ingestion/extractors/glyph_decoder.py` reads the glyph numbers that were actually printed and works backwards through the font's own shaping rules (cmap and GSUB) to the Unicode text that produces them. It then restores logical order for signs drawn before their consonant (ि) or above the next one (reph).

The result is tested, not assumed. `roundtrip.py` shapes every extracted word again with HarfBuzz and compares the glyphs with those in the PDF: **46,646 of 46,647 words match**. The remaining word, “र्इ”, is a misprint in the source. 42,059 characters differ from the PDF's own text layer. Ingestion stops if any character cannot be decoded or if fewer than 99.9% of words match.

OCR is not used, because both files contain real text. A scanned PDF would fail these checks and be rejected. OCR support is on the TODO list.

Misprints in the official documents are kept.

## Structure

One parser with a small grammar for each language reads Parts, Articles, sub-articles, clauses, provisos (“Provided that” / “तर”), explanations and schedules. A number is accepted only when it continues a sequence, so a line that happens to begin with “(2)” inside a cross-reference is not mistaken for a clause. Ingestion fails unless articles and parts form complete sequences. Both files give 35 parts, 308 articles and 9 schedules.

Provision ids describe position and are the same in both languages: `a17.2.a` is Article 17(2)(a), धारा १७(२)(क).

## Matching the languages

Structure proposes the match and three checks test it:

1. **Cross-references**: both texts must mention the same article numbers.
2. **Meaning**: similarity of multilingual embeddings.
3. **Neighbours**: no sibling clause may be clearly closer in meaning.

| Status | Meaning | Count |
| --- | --- | --- |
| Verified | Set only by an administrator, never by the program | 0 |
| Automatically aligned | Passed every check | 2,120 |
| Requires review | Cross-references, division or meaning differ | 5 |
| Ambiguous | Another clause looks closer | 3 |
| Unmatched | Present in one language only | 6 |

Readers see a notice on every clause in the last three groups. Administrators can change the status or the paired clause; each change is kept with its note, and running the ingestion again never overwrites a human decision.

### Real differences found between the official documents

- **Article 286(5)** differs in substance: the Nepali has two clauses, the English is worded differently and refers to Article 84.
- **Articles 242(8), 250(7) and 250(8)** are divided differently.
- **Preamble**: the closing paragraphs are merged differently.

These should be checked by someone qualified before anyone relies on the English.

## Versions

An uploaded document is a new version. Processing it does not change what readers see, and publishing is a separate, audited step that replaces both languages together.

## The owner's decisions, 30 December 2026

`backend/app/services/editorial.py` arranges three places as the site's owner decided. It moves official text only; a test compares every word before and after.

- **Preamble**: the Nepali paragraphs 5 and 6 stand beside the one English paragraph that covers both; the last Nepali paragraph stands beside the last two English ones.
- **Article 250(8)**: shown as its own clause. The Nepali PDF prints “८)” without the opening bracket, so it had been read as part of clause (7).
- **Article 242(8)**: kept as printed, with a note that “र” appears to be a misprint for “तर”.
- **Article 286(5)**: unchanged, with a note that the two official texts differ. A wording offered for it was 74% the same as the official clause (6), so it was not used. An official source is still needed.
