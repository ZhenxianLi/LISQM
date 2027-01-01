# Changelog

Notable changes to the list. This file is generated from `data/updates.yaml`; the same notes are on the website (https://zhenxianli.github.io/LISQM/updates.html) and in its Atom feed.

## 2027-01-01: Version 0.7.11: Kirin Hypha v1.1.60 in the validation

- The validation runs Kirin Hypha v1.1.60 in place of v1.1.59: its values are the same within 0.1 %.

## 2027-01-01: Version 0.7.10: refmap-psychoacoustics fixes and chethandvg/psychoacoustics added

- refmap-psychoacoustics checked again: the entry notes a December 2026 fix to its aural-detectability code and a new output of its psychoacoustic annoyance function.
- Added chethandvg/psychoacoustics, a new Rust library with Python and WebAssembly bindings that computes the ISO 226:2023 equal-loudness contours (not yet released as a package).

## 2026-12-30: Version 0.7.9: phonometry 4.2.0, the differences only

The results pages of [ECMA-418-2 loudness](https://zhenxianli.github.io/LISQM/validation/loudness-ecma-418-2.html) and
[tonality](https://zhenxianli.github.io/LISQM/validation/tonality-ecma-418-2.html) now say how far phonometry 4.2.0 is
from sottek-hearing-model, and no longer look for the cause in its code. LISQM shows where numbers differ; finding out
why is up to the authors of a project.

## 2026-12-30: Version 0.7.8: soneflow 0.6.0 and its sharpness

The author of soneflow sent [a correction of its entry](https://github.com/ZhenxianLi/LISQM/issues/10), checked by
LISQM against the source of version 0.6.0. The
[entry](https://zhenxianli.github.io/LISQM/projects/soneflow.html), which described version 0.3.0, now says that
soneflow computes the sharpness of DIN 45692 since version 0.4.0, that its Rust stream can return the specific
loudness of every frame, and that it uses NEON on aarch64.

LISQM ran this sharpness on 200 of its sound samples. It agrees with that of MoSQITo within 0.35 %, and is
typically 1.2 % from that of SQAT
([results](https://zhenxianli.github.io/LISQM/validation/sharpness.html)).

## 2026-12-30: Version 0.7.7: phonometry 4.2.0

The author of phonometry sent [corrections of its entry](https://github.com/ZhenxianLi/LISQM/issues/9), checked by
LISQM against the source of version 4.2.0. The [entry](https://zhenxianli.github.io/LISQM/projects/phonometry.html)
now says:

- since version 4.1.0 the loudness of ISO 532-2 and the loudness, roughness and fluctuation strength of ECMA-418-2
  take a different sound at each ear;
- which functions implement ISO 1996-2, IEC 61400-11, NT ACOU 112, ISO/PAS 1996-3 and EPNL, and how they were checked;
- which results changed with versions 4.1.0 and 4.2.0, and what to know before comparing its numbers;
- it needs Python 3.12 or newer, and is on conda-forge too.

LISQM ran version 4.2.0 on all its sound samples. The
[ECMA-418-2 loudness](https://zhenxianli.github.io/LISQM/validation/loudness-ecma-418-2.html) of phonometry 4.1.0 was
too low for tones, by up to 4.6 %, because a small constant was added in the wrong place. 4.2.0 agrees with
sottek-hearing-model within 0.03 % for 179 of 198 samples. Four differ by more than 1 %, among them pink noise of
100 dB by 8.7 %, because a rounding error at the start of a sound now shows; the
[tonality](https://zhenxianli.github.io/LISQM/validation/tonality-ecma-418-2.html) of some samples changes too. The
results pages say how much and why.

## 2026-12-30: Version 0.7.6: results of commercial software are welcome

LISQM cannot run commercial software itself. If you have a licence for a program that computes psychoacoustic
metrics, such as ArtemiS SUITE from HEAD acoustics, you are welcome to contribute the values it gives for LISQM's
sound samples. They are used as reference values, with which the open implementations are compared, and are marked
with their source.

[How to prepare and send the results](https://zhenxianli.github.io/LISQM/validation/commercial-software.html) says
which files and settings to use, and has the table to fill in.

## 2026-12-29: Version 0.7.5: zwickerloudness in the validation

LISQM ran zwickerloudness, a program in C from 2011, on 200 of its sound samples. It is the only implementation of
[Zwicker loudness according to DIN 45631:1991](https://zhenxianli.github.io/LISQM/validation/loudness-zwicker--din-45631-1991.html)
in the validation, so its values have a page of their own and are not compared with those of another project:

- a 1 kHz tone of 40 dB, which has 1 sone by definition, has 1.44 sone;
- its loudness is typically twice the one that SQAT gives with ISO 532-1:2017. Most of this comes from its tool for the
  band levels, which reads the peaks behind wide filters; eight constants that differ from those of deeuu/loudness
  change little. The page has the details.

The [overview](https://zhenxianli.github.io/LISQM/validation/overview.html) now has 105 of the 181 entries of the list
as run, from 30 projects; 10 are missing.

## 2026-12-29: Version 0.7.4: an overview of what has been run

A [new page of the validation](https://zhenxianli.github.io/LISQM/validation/overview.html) says which projects and
functions of the list LISQM has run on its sound samples, and which it has not, with the reason:

- a table of the projects and the metrics, with a mark for what is run, missing, computed by the code of another listed
  project, or not run;
- what is missing: 11 of the 181 entries of the list, from ITA-Toolbox, the codes of Swift and Gee,
  PsychoacousticParametersMeasurer and zwickerloudness;
- every function of the list, with a link to its results.

Long names of projects break between their words again in the timeline and the side panels.

## 2026-12-29: Version 0.7.3: six more MATLAB projects in the validation

LISQM ran six more of the listed projects in MATLAB, on the same sounds and with the same settings as the others. The
[Validation page](https://zhenxianli.github.io/LISQM/validation.html) now has 30 implementations:

- iso532-3 (tv2018.m), which its readme calls the reference code of ISO 532-3: its
  [loudness](https://zhenxianli.github.io/LISQM/validation/loudness-moore-glasberg-time-varying.html) and that of
  phonometry are typically within 0.3 % of each other, and differ by up to 19 % for tones of 20 and 50 Hz;
- AARAE and PsySound3: the
  [loudness of Chalupper and Fastl (2002)](https://zhenxianli.github.io/LISQM/validation/loudness-zwicker--chalupper-fastl-2002.html),
  new in the validation, typically 0.7 % apart; the Daniel & Weber
  [roughness](https://zhenxianli.github.io/LISQM/validation/roughness-daniel-weber.html); and the
  [loudness of Glasberg and Moore (2002)](https://zhenxianli.github.io/LISQM/validation/loudness-moore-glasberg-time-varying--glasberg-moore-2002.html),
  the same in both within 0.05 %. AARAE's ISO 532-1 loudness is within the tolerance of the standard for its five
  stationary test signals;
- the HAW loudness tool: the loudness of Glasberg and Moore (2002);
- the Auditory Modeling Toolbox: the
  [loudness of Moore et al. (2016)](https://zhenxianli.github.io/LISQM/validation/loudness-moore-glasberg-time-varying--moore-2016.html),
  typically 21 % higher than that of iso532-3 (tv2018.m), as its scale takes every sound to be 3 dB louder;
- refmap-psychoacoustics: the loudness, tonality and roughness of ECMA-418-2, with the same values as SQAT, whose code
  for them comes from it; the
  [psychoacoustic annoyance of Widmann (1992)](https://zhenxianli.github.io/LISQM/validation/psychoacoustic-annoyance--widmann-1992.html);
  and a [sharpness](https://zhenxianli.github.io/LISQM/validation/sharpness.html) that starts from the loudness of
  ECMA-418-2 instead of Zwicker loudness, so that it differs more from the others than they do from each other.

The pages say what the code of these projects does differently. ITA-Toolbox and the codes of Swift and Gee are not run yet.

## 2026-12-29: Version 0.7.2: SQAT and fluctuation-strength-TUe run in MATLAB

The validation results of SQAT v2.0 and fluctuation-strength-TUe 1.0 now come from MATLAB R2025b, for which their
code is written, instead of GNU Octave 11.1.0:

- SQAT's functions for ECMA-418-2, which GNU Octave cannot read, are now compared with the others: its
  [loudness](https://zhenxianli.github.io/LISQM/validation/loudness-ecma-418-2.html) and
  [tonality](https://zhenxianli.github.io/LISQM/validation/tonality-ecma-418-2.html) are those of MetaSona, PySQA
  Web and sottek-hearing-model within 0.001 %. Its
  [roughness](https://zhenxianli.github.io/LISQM/validation/roughness-ecma-418-2.html) differs from that of
  sottek-hearing-model by up to 1.6 % (less than 0.005 asper_HMS), as the two compute the percentile over time by
  different rules;
- SQAT's loudness, sharpness, Aures tonality and EPNL are the same in both programs. Its Daniel & Weber roughness,
  which is sensitive to rounding errors in some sounds, changed by more than 1 % in four of 199 samples; the
  fluctuation strength changed by at most 1.3 %, and the psychoacoustic annoyance by at most 0.4 %.

## 2026-12-28: Version 0.7.1: PySQA Web 0.7.0

The entry of [PySQA Web](https://zhenxianli.github.io/LISQM/projects/pysqa-web.html) now describes its release
v0.7.0 of 2026-12-27, the version that LISQM ran for its validation:

- its validation suite now also has the test signals of ISO 532-1 (Annex B.4 and B.5) and of DIN 45692, 77
  modulated tones for the Daniel & Weber roughness and more tones for TNR and PR;
- N5 of ISO 532-1 loudness leaves out the silence at the start and the end of a file, and the overall TNR and PR
  are those of the largest tone, prominent or not.

## 2026-12-28: Version 0.7.0: independent validation, the listed implementations on the same sounds

LISQM now runs listed implementations itself: 24 implementations of 17 metrics, on the same 224 sound samples and
with the same settings. The numbers are side by side on the
[Validation page](https://zhenxianli.github.io/LISQM/validation.html), apart from what each project reports about
itself:

- for each metric and edition, how far apart the implementations are, each of them against the median of all and
  against every other one, and against the values that a standard or the definition of a unit gives;
- levels in dB, such as the tone-to-noise ratio and the tonal audibility, compared by their difference in dB, with
  the number of samples in which each implementation finds a tone;
- what the code of the implementations does differently, with links to the lines, and how each one was called;
- every value to download (CSV and JSON), the sound samples, and what is needed to repeat the runs.

Agreement shows that implementations compute the same numbers, not that they are right, and this is not a test of
conformance. Implementations that have not been run are listed with the reason. Corrections, sound samples and
runners for other implementations are welcome.

## 2026-12-19: Version 0.6.1: PySQA Web checked again

[PySQA Web](https://zhenxianli.github.io/LISQM/projects/pysqa-web.html) has made its first releases (v0.4.0 to
v0.6.0) and added several metrics; its entry was checked again.
- Its former in-house fluctuation strength, which was not assigned to a listed model, has been removed by the
  project; it now offers ECMA-418-2 fluctuation strength, ported from ecma418-torch.
- Newly listed: Aures tonality (ported from SQAT), ISO/TS 20065 tonal audibility, ECMA-74 TNR and PR, the
  Aures, von Bismarck and Fastl sharpness weightings, binaural ECMA-418-2 loudness and roughness, and the
  Zwicker–Fastl, More (2010) and Di et al. (2016) annoyance models.
- The checks of its validation suite are now recorded for every metric.

## 2026-12-18: Version 0.6.0: a project map on every project page

Every project page with a recorded relation now has a project map: the lines of the
[whole map](https://zhenxianli.github.io/LISQM/projects/map.html) that join the project to other projects (code
ported or adapted, the author's own code, use at run time, results checked against another project, the same
contributor), with the same colours and legend, followed by the same lines in words. Projects without a recorded
relation have no such section.

## 2026-12-15: Version 0.5.19: independent validation planned for version 0.7

The independent validation of every listed implementation is now planned for version 0.7 instead of 0.6. Ideas
and sound samples are still welcome on the
[Validation page](https://zhenxianli.github.io/LISQM/validation.html).

## 2026-12-02: Version 0.5.18: soneflow listed again, iso532_2_loudness added

- iso532-1-rs has been renamed soneflow by its author and published in a new repository,
  [cclin99/soneflow-rs](https://github.com/cclin99/soneflow-rs), with releases since 25 November 2026. It is
  listed again under ISO 532-1:2017 Zwicker loudness as a newly released project, on its own page under its
  new name: stationary, time-varying and streaming loudness in Rust, with a C interface and a Python module,
  compared with MoSQITo 1.2.1.
- Added iso532_2_loudness, a new Rust crate for ISO 532-2:2017 Moore–Glasberg loudness of stationary sounds;
  its tests compare it with values from phonometry.

## 2026-12-01: Version 0.5.17: Broken Zenodo citation links removed from three entries

- PsychoacousticMetrics.jl: removed a citation link to Zenodo that no longer works.
- ZwickerLoudness.jl: removed the Zenodo DOI link from "How to cite", because it no longer opens.
- ZwickerLoudnessAudio.jl: removed the Zenodo DOI link under "How to cite", which no longer opens.

## 2026-11-25: Version 0.5.16: Sottek Hearing Model tonality from 2018

The tonality of the Sottek Hearing Model now starts with ECMA-74:2018 (15th edition), which added it as
Annex G, with the hearing model as Annex F; its line on the timeline begins in June 2018.

## 2026-11-25: Version 0.5.15: where Sottek Hearing Model tonality comes from

- ECMA-74 held two different tonal methods. The tonality page now says that the Sottek Hearing Model and
  its tonality were added to ECMA-74 as Annexes F and G in its 15th edition (June 2018) and became
  Clauses 5 and 6 of ECMA-418-2 in 2020, and that they are not the tone-to-noise ratio and prominence ratio
  of Annex D, which moved to ECMA-418-1.
- The 4th edition of ECMA-418-2 computes tonality as the 3rd does; the page no longer suggests otherwise,
  and pySQAT's comparison with SQAT v1.3 (3rd edition) says so.

## 2026-11-23: Version 0.5.14: independent validation planned for version 0.6

LISQM has a new tab, Validation. The next step for the list is to check every listed implementation
independently: to run each one on the same sound samples, with the same settings, and to publish the
numerical results side by side. This is the goal of version 0.6. Ideas and sound samples are welcome now,
through two forms on GitHub; the
[Validation page](https://zhenxianli.github.io/LISQM/validation.html) says what helps.

## 2026-11-18: Version 0.5.13: iso532-1-rs is under status unknown

The repository of iso532-1-rs has returned "not found" since 2026-11-15; it could still be opened on 2026-11-01.
The entry is under *Status unknown* until it can be opened again, with what its code implemented then: ISO
532-1:2017 Zwicker loudness in Rust. It is no longer listed on the Zwicker loudness page for now.

## 2026-11-15: Version 0.5.12: ISO 532 parts 1 to 3 reach the DIS stage

- The second edition of ISO 532-1 (Zwicker loudness) has moved from committee draft to draft International Standard, ISO/DIS 532-1, registered on 2026-11-10.
- The second edition of ISO 532-2 (Moore–Glasberg loudness) has moved from committee draft to draft International Standard, ISO/DIS 532-2.
- The second edition of ISO 532-3 (Moore–Glasberg–Schlittenlacher loudness) has reached the enquiry stage as ISO/DIS 532-3.

## 2026-11-01: Version 0.5.11: PySQA Web added; computations not assigned to a listed model

- Added PySQA Web, a new web application for sound quality analysis that computes ECMA-418-2 tonality and
  loudness with adapted sottek-hearing-model code and calls MoSQITo and sottek-hearing-model for its other
  metrics.
- A project page can now list what a project computes without filing it under a model or edition of the list,
  under "Not assigned to a listed model". PySQA Web's fluctuation strength is the first: its README calls it
  "D&W", its code "after Zwicker & Fastl", its documentation an in-house model; the page says so, and the
  metric pages do not count it.
- phonometry: the link to its fluctuation-strength source file now points to the file's new path.
- rota-order: links and function names updated for its version 0.8.0, which renamed the Python package from
  `rota` to `rota_order`.

## 2026-10-27: Version 0.5.10: rota-order added

Added rota-order (ROTA), a newly released Python library for order analysis of noise and vibration from rotating
machinery. It computes the ECMA-418-1:2024 tone-to-noise ratio and prominence ratio of machine orders along a
run-up, and since its version 0.6.0 it wraps MoSQITo, sottek-hearing-model and SQAT to bin loudness, sharpness,
roughness and tonality along rpm; the project map shows these links.

## 2026-10-17: Version 0.5.7: SQAT v2.0 and ecma418-torch

- SQAT v2.0 is out. Its 4th-edition ECMA-418-2 functions and the Widmann annoyance model are now in a release,
  the release is under the GPL, and the SQAT page says what changed from v1.3.
- The SQAT page and the Languages page describe the graphical interface that SQAT added in v2.0, which follows
  the layout of pySQAT's interface, as the header of its code says; the FAQ and the pySQAT page say the same,
  and the FAQ names the SQAT version that pySQAT ports (v1.3).
- Added ecma418-torch, a newly released Python package with differentiable ECMA-418-2:2025 roughness and
  fluctuation strength in PyTorch. It was found by the scheduled search for new projects.

## 2026-10-14: Version 0.5.6: the maps agree

The whole project map now shows every line of every metric page's map: a project with its author's own code for
one metric and ported code for another has both lines, and a comparison for one metric is drawn beside a code
line for another. Only a same-contributor line is left out beside a line of the author's own code.

## 2026-10-10: Version 0.5.5: the map before the implementations

On each metric page the project map now comes right after the editions, before the table of implementations.
On the Projects page the legend of the map is back above the picture.

## 2026-10-10: Version 0.5.4: metric maps keep to their metric

A line on the map of a metric page now joins only projects listed for that metric; the whole project map still
shows every recorded relation.

## 2026-10-10: Version 0.5.3: the Projects page

The Projects page opens with how its lists are ordered, then the project map with its legend under it.

## 2026-10-10: Version 0.5.2: tidier maps and links

- On the map of each metric page, projects that no line joins are laid out in rows instead of a column.
- A link to a standard or a paper opens the Standards page at its whole row, which is marked.

## 2026-10-09: Version 0.5: search

A search field in the tab bar finds metrics, standards and papers, projects and function names; on phones it
opens from the Search button. On the Projects page, a filter shows only the projects that match, for example a
language, a licence or a metric.

- The project map gives every line its own end, so that lines no longer meet at one point, and joins every
  pair of projects that share a contributor. Code from another project is "ported or adapted"; projects that
  no line joins are drawn as boxes without lines, also on the map of each metric page.
- Each standard or paper on the Home timeline links to its entry on the Standards page.
- All text has one reading width; only tables, the timeline and the maps are wider.
- Validation tags name HEAD acoustics ArtemiS SUITE wherever a project compared its results with it, now also
  for SQAT's ECMA-418-2 loudness, roughness and tonality.
- Metric pages and the Languages page flag licences that limit use; the FAQ says what a listing does not
  certify.
- Corrections from a review of the site.

## 2026-10-08: Version 0.4: the project map

A new page, the [project map](https://zhenxianli.github.io/LISQM/projects/map.html), shows how the listed
projects are connected: code ported or adapted from another project, the author's own code, use at run time,
results checked against another project, and shared contributors.

## 2026-10-08: Licence: CC BY 4.0 for the data and the text

The data and the text of LISQM are now released under CC BY 4.0: they may be reused, also commercially, with
credit. The code that builds the website stays under MIT. Versions up to 0.3.0 remain available under MIT.

## 2026-10-07: Version 0.3: ported code, citations and new projects

Method pages show which implementations were ported from which; a comparison with an implementation's own
source is marked as such. A new section, *Before you compare numbers*, lists the settings that make correct
implementations give different results.

- Every project page says how to cite the project, and all references are available as BibTeX.
- New projects: ITA-Toolbox, Mosqito.NET, two legacy MATLAB tools, and PsyTools in a new group,
  *Status unknown*.
- SQAT and MoSQITo (widely used) and sottek-hearing-model (a very good implementation) come first, in bold.
- Each project page explains its kind: library/toolbox, research code, application, plug-in or reference
  program.
- The monthly refresh also reports broken links.

## 2026-10-07: Version 0.2: how each implementation was validated

A new section, *How it was validated*, says what each project checked, against what, and with what result.
Validation tags name the reference, for example "compared with MoSQITo".

- On the home page, "+ more" opens the remaining projects in place.
- Edition labels link to the standard or paper.

## 2026-10-07: Two newly released projects

Added PsychoacousticMetrics.jl, a Julia library, and Kirin Hypha, a measurement plug-in for audio workstations
written in Rust. Both were found by the first scheduled search for new projects.

## 2026-10-06: Version 0.1: the first public version

LISQM starts with 32 projects in eight languages and 22 methods, from Zwicker loudness to aural detectability.
Every implementation is tied to the standard edition or model paper it follows, with links to its sources.
Repository and package data are refreshed monthly.
