# Research governance, authorship, and licensing

**Project:** Axiom Breaker  
**Governance record date:** 2026-12-10

## 1. Authorship and copyright notice

The project identifies its author as:

**Aly Hussein Zopair (علي حسين زبير ALY HUSSEIN ZOPAIR)**

Copyright © 2026 Aly Hussein Zopair.

This notice is an authorship and copyright attribution for original project materials authored by the named author. It does not claim exclusive ownership of:
- general ideas, algorithms, mathematical facts, scientific methods, or techniques that are not protected by copyright;
- third-party code, libraries, datasets, documents, images, or other materials;
- public-domain material or material made available under separate license terms;
- contributions made by other authors, whose rights remain subject to their applicable terms.

A repository-level copyright line is not a substitute for checking the provenance and license of each incorporated component. Where authorship or ownership is uncertain, do not assert exclusive ownership until the provenance is resolved.

## 2. Repository license

The repository includes an MIT License in the root `LICENSE` file. The license permits use, copying, modification, distribution, sublicensing, and sale of the covered software, subject to preservation of the copyright and permission notice and the license's warranty disclaimer.

The MIT License is permissive; it does not mean that the author gives up copyright ownership. It grants the permissions stated in the license.

The license applies to project materials that the copyright holder is entitled to license. It does not override:
- licenses attached to third-party components;
- dataset terms, privacy restrictions, or database rights;
- trademarks, patents, or other rights not granted by the MIT License;
- separate terms explicitly attached to a particular artifact.

Do not add a blanket claim that every file in every branch is exclusively owned by the named author without a file-level provenance review.

## 3. Third-party materials and dependency policy

The documented core runtime uses the Python standard library and describes no required third-party runtime package. The optional Ollama integration is an external local service interface, not a bundled model or a grant of rights over Ollama or model assets.

Before adding any third-party code, package, model, dataset, benchmark task, or substantial text:
1. identify the source and exact version or revision;
2. record the copyright holder and license or terms of use;
3. check compatibility with the repository's MIT distribution;
4. retain required notices and attribution;
5. add the material to a third-party notices inventory where appropriate;
6. avoid copying material when its license or provenance cannot be established.

No third-party code or dataset should be presumed MIT-licensed merely because it appears in this repository.

## 4. Attribution and citation

Use [CITATION.cff](../CITATION.cff) as the machine-readable software citation metadata. For scholarly or technical reuse, cite the repository version or commit actually used, rather than citing a moving branch name alone.

Suggested citation:

> Zopair, A. H. (2026). *Axiom Breaker* (Version 0.1.0) [Computer software]. https://github.com/zopair/Axiom-Breaker

For a result or report, cite the specific report and commit that contain the evidence. Do not cite the software citation as though it were a peer-reviewed paper.

## 5. Contribution and provenance rules

Contributions should preserve:
- the original author attribution and applicable license notices;
- explicit attribution for separately authored contributions;
- source and license records for imported material;
- a distinction between implementation contributions and scientific validation;
- a reproducible record of protocol changes and deviations.

A code contribution does not automatically establish that the contributor designed or validated the scientific method. Likewise, writing a report does not independently validate the underlying experiment.

## 6. Scientific integrity

Scientific statements must be bounded by the evidence documented in [Scientific Scope and Evidence](SCIENTIFIC_SCOPE_AND_EVIDENCE.md).

In particular:
- tests establish only the assertions they execute;
- finite-sample agreement is not formal proof;
- reproducible output is not necessarily valid experimental design;
- a hash establishes artifact identity, not absence of bias or post hoc choices;
- a single support-consistent explanation may still be wrong;
- small constructed task sets do not establish population-level performance;
- claims of improvement require fair baselines and suitable uncertainty analysis.

Preserve negative results and failure cases. Do not remove, rewrite, or selectively report them to create a stronger impression of capability.

## 7. Legal scope

This document records project attribution and the repository's stated licensing approach. It is not a legal opinion and does not determine ownership where employment, contract, joint authorship, third-party rights, or other facts may apply. For a commercial release, institutional transfer, patent filing, or disputed ownership question, obtain jurisdiction-specific legal review.
