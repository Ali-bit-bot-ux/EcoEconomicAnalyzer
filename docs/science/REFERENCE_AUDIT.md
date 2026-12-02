# Reference audit of the AgroAdvisor dataset

Date of verification: 2026-12-03. Scope: `dataset/references.json`, `dataset/drought_practices.json`,
`dataset/soil_crop_mitigation_matrix.json`.

Rules used: a reference is kept only if its record exists in Crossref (DOI returns HTTP 200) or on an
official publisher/FAO page that was opened. Title, authors, year and journal are copied from that record.
`key_findings` contain only what was read in the abstract (or text) of the source. Quotes below are
under 15 words and come from the abstract that was read. Abstracts were read via the Crossref record,
Europe PMC, OpenAlex or RePEc/IDEAS (publisher pages of Elsevier and Nature returned 403 or redirects to
a login); the DOI link in the dataset leads to the publisher page.

## 1. Removed references (7)

All seven were checked with the Crossref bibliographic search (title + authors) and found to have no
matching record. The identifiers `GALE|A...` are internal Gale document numbers that cannot be resolved
without a Gale subscription; `ICARDA-RR-2021-07` and `KAZ-AGRO-2023-PUB` are not DOIs, ISBNs or URLs.
Crossref returned only unrelated records for them (for the Ayars item the real paper has a different title
and author list, see REF-AYARS-2015).

| Old id | Claimed citation | Check | Result |
|---|---|---|---|
| REF-GALE-001 | Al-Omran, Falatah, Terry 2021, Agric. Water Manage. | Crossref bibliographic query on title and authors | no matching record |
| REF-GALE-002 | Halvorson, Black 2022, Agron. J. | same | no matching record |
| REF-GALE-003 | Farooq, Wahid, Siddique 2020, Plant Physiol. Biochem. | same | no matching record |
| REF-GALE-004 | Ayars, Fulton, Schwankl 2023, Irrig. Sci. | same | closest hit is a different paper (Ayars, Fulton, Taylor 2015) |
| REF-GALE-005 | Schneider, Don, Hennings 2021, Soil Tillage Res. | same | no matching record |
| REF-ICARDA-001 | Sommer, de Pauw, Karimov 2021, ICARDA Research Reports | same | no matching record, no resolvable id |
| REF-KAZNIIZIR-001 | Suleimenov, Akshalov, Esimbekov 2023, КазНИИЗиР | same (Russian title) | no matching record, no resolvable id |

Every number that was attributed to these sources in the old `key_findings`, in the matrix
`scientific_basis` texts (for example hydrogels extend water availability "from 2 to 9-11 days",
chickpea tolerates "40 days without rain", sunflower pollen overheating mitigated by boron) was removed.
The practice and matrix numbers themselves were NOT changed (they are now marked as having no source for
the number, see section 3).

## 2. New and kept references (20)

`access` is `abstract` unless stated. Numbers in the dataset appear only where the abstract has them.

| Id | DOI / URL | What was read |
|---|---|---|
| REF-AYARS-2015 | https://doi.org/10.1016/j.agwat.2015.01.001 | Abstract (RePEc): "has been used in California for over 30 years." No quantitative results. |
| REF-PITTELKOW-2015 | https://doi.org/10.1016/j.fcr.2015.07.020 | Abstract (Europe PMC): wheat -2.6%; "No-till performed best under rainfed conditions in dry climates". |
| REF-ZHAPAYEV-2023 | https://doi.org/10.54910/sabrao2023.55.5.33 | Abstract (Crossref): Southeast Kazakhstan, "inferior only by 0.25 and 0.15 t/ha with no-till". Sentence is ambiguous. |
| REF-CUTFORTH-1997 | https://doi.org/10.4141/p96-153 | Abstract (OpenAlex): tall stubble raised yield and WUE "by about 12%"; ET unaffected. |
| REF-CAMPBELL-1992 | https://doi.org/10.1080/00224561.1992.12456684 | Abstract (OpenAlex): "averaged 34% for standard short stubble compared to 50% for tall stubble". |
| REF-MCCONKEY-1996 | https://doi.org/10.4141/cjps96-118 | Abstract (Crossref): "Wheat yields immediately on the previous oilseed strips averaged 6 and 17% less". |
| REF-MCCONKEY-1997 | https://doi.org/10.4141/s95-067 | Abstract (Crossref): "Subsoiling had little effect on wheat yields and no effect on crop water use." |
| REF-ZHENG-2023 | https://doi.org/10.1016/j.agwat.2023.108290 | Abstract (OpenAlex): "average increases of 12.8% and 17.2% on yield and WP respectively". |
| REF-WU-2022 | https://doi.org/10.7717/peerj.12861 | Abstract (Crossref): "AMF inoculation increased 23.0% crop yields based on 13 popular crops". |
| REF-KETTLEWELL-2010 | https://doi.org/10.4236/as.2010.13017 | Abstract (OpenAlex): yield rose when applied "at flag leaf stage", fell at less sensitive stages. |
| REF-SHEMI-2021 | https://doi.org/10.1038/s41598-021-82264-7 | Abstract (Crossref): pot experiment; "application of GB was the most effective among all compounds". |
| REF-QIN-2015 | https://doi.org/10.1038/srep16210 | Abstract (Crossref/Europe PMC): mulching raised yield, WUE, NUE "by up to 60%". |
| REF-DENG-2019 | https://doi.org/10.3390/su11247039 | Abstract (Crossref): biodegradable film "increased WUE in the crops by 64.5-73.1%" vs bare soil. |
| REF-THEVS-2017 | https://doi.org/10.3390/w9110842 | Abstract (Crossref): "Crop water consumption was reduced by 10-12% under influence of a shelterbelt". Modelled, not a field trial. |
| REF-PRATHAPAR-2005 | https://doi.org/10.1002/ird.205 | Abstract (OpenAlex): "Wheat and cotton yields in gypsum slotted plots were higher than the other plots." |
| REF-FERERES-2006 | https://doi.org/10.1093/jxb/erl165 | Abstract (OpenAlex): supply level that "permits achieving 60-100% of full evapotranspiration". Crossref year is 2006 (online); the journal volume is 2007. |
| REF-ISMAIL-2007 | https://doi.org/10.1016/j.clay.2006.12.005 | Abstract from a university repository copy (aun.edu.eg), not the publisher page: 4% clay, yield about 2.5 times, water saving 45-64%; container trials. |
| REF-MA-2024 | https://doi.org/10.3390/agronomy14122763 | Abstract (Crossref): "increased the crop yield by 12%, nitrogen use efficiency by 27%". |
| REF-KULMEDOV-2022 | https://doi.org/10.24425/jwld.2022.140381 | Abstract (Crossref): drip irrigation of cotton in Turkmenistan; no numbers in the abstract. |
| REF-FAO-056 | https://www.fao.org/4/x0490e/x0490e00.htm | `metadata_only`: title, authors, year, series number and table of contents opened. Used only as the ET calculation method. |

## 3. Evidence level of the 17 practices

Counts: literature 0, partial 16, unverified 1. No practice reaches `literature`, because for none of
them does a source that was read contain the effect number used in the dataset.

| Practice | Level | Sources | Source vs our number |
|---|---|---|---|
| no_till_stubble | partial | PITTELKOW, ZHAPAYEV, CUTFORTH | no evaporation figure in sources; wheat yield -2.6%; no-till below plough in SE Kazakhstan; ET not changed by stubble height |
| deep_subsoiling_chiseling | partial | MCCONKEY-1997 | infiltration up, yield and water use little changed; no figure for 40-60% |
| snow_retention_kulisy | partial | CAMPBELL, MCCONKEY-1996 | contradicts: average +13 mm, maximum 48 mm per year vs our +50-100 mm |
| superabsorbent_hydrogels | partial | ZHENG | yield +12.8%, water productivity +17.2%; no moisture-capacity figure |
| mycorrhizal_inoculation | partial | WU | yield +23.0%; no root-zone figure |
| subsurface_drip_irrigation | partial | AYARS | qualitative only |
| surface_drip_fertigation | partial | KULMEDOV | qualitative only |
| antitranspirant_spraying | partial | KETTLEWELL | yield falls if applied at the wrong stage; no transpiration figure |
| foliar_osmoprotectants | partial | SHEMI | pot trial on maize, glycine betaine only; our K + proline mix not tested |
| interrow_shallow_harrowing | unverified | none | no source found |
| organic_mulching | partial | QIN | yield/WUE up to 60%; no evaporation figure |
| biodegradable_plastic_mulch | partial | DENG | yield and WUE vs bare soil; no irrigation-norm figure |
| shelterbelts_agroforestry | partial | THEVS | contradicts: modelled -10-12% crop water use vs our -20-25% transpiration |
| gypsum_amendment_solonetz | partial | PRATHAPAR | Pakistan field trial, no figures; our 3-6 times and 4-8 t/ha not in abstract |
| deficit_irrigation_scheduling | partial | FERERES, FAO-056 | supply 60-100% of ET; no 25-35% saving figure |
| clay_amendment_sand | partial | ISMAIL | contradicts: source dose is 4% by mass (about 120 t/ha, our calculation) vs our 15-30 t/ha |
| humic_acid_root_stimulation | partial | MA | yield +12%; weaker in alkaline soils and with low rainfall, while our applicability includes solonetz and semi-desert |

Matrix entries: 8 `partial`, 2 `unverified` (MAT-SUNFLOWER-CHERNOZEM, MAT-SAFFLOWER-SEMIARID: no source
read for the crop). All `expected_yield_loss_reduction` figures remain expert estimates without a source.

## 4. Matrix corrections

- MAT-CROPS-SOLONETZ and MAT-SAFFLOWER-SEMIARID recommended `deep_subsoiling_chiseling`, whose
  `soil_applicability` excludes both soils. The only subsoiling source read (McConkey 1997) is on a
  Canadian wheat soil, so applicability was not extended and the practice was removed from both entries.
- Text kept consistent: in MAT-CROPS-SOLONETZ the long-term action "gypsum under deep non-inversion
  ploughing with a tiered plough" now reads "gypsum 4-8 t/ha with incorporation" (RU and KK). The
  gypsum practice protocol itself already says "deep incorporation". MAT-SAFFLOWER-SEMIARID had no
  tillage text. In MAT-BARLEY-CHESTNUT the institute name was removed from "local-selection varieties".
- `scientific_basis` and `scientific_basis_kk` of all 10 entries were rewritten to name only the sources
  above and state what they do and do not show.

## 5. Not verified

- None of the effect numbers in `estimated_water_saving_percent` or `expected_yield_loss_reduction`
  (they are unchanged and unsourced).
- Almost all sources are from Canada, China, Pakistan, California or are global meta-analyses. Only
  REF-ZHAPAYEV-2023 (SE Kazakhstan) and two Central Asian items (THEVS, KULMEDOV) are regional; none is
  specific to the grain belt soils used in the dataset.
- Only abstracts were read, not full texts. REF-ISMAIL-2007 was read through a university copy of the
  abstract. REF-FAO-056 content (Kc tables) was not read, only title and contents.
- Doses and protocols in `implementation_protocol` (kg/ha, depths, spacing) have no source.
- Not searched in the Kazakh or Russian literature databases (CyberLeninka, Kazakh journals); a
  Kazakh grain-belt source for no-till, snow retention and gypsum would strengthen the dataset.
