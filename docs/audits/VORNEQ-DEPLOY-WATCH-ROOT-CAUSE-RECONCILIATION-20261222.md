# VORNEQ-DEPLOY-WATCH-ROOT-CAUSE-RECONCILIATION-20261222

**Document class:** Independent evidence reconciliation — read-only  
**Repository:** `13640226/VORNEQ`  
**Issues:** [#448](https://github.com/13640226/VORNEQ/issues/448) · [#544](https://github.com/13640226/VORNEQ/issues/544)  
**Prepared:** 2026-12-22  
**Matched deployment window:** 2026-11-10 through 2026-12-16 (UTC)

> Evidence record only. This document does not authorize or perform deployments, change code/workflows, change release gates, or close issues.

## 1. Executive summary

| Measure | Result |
|---|---:|
| Environment-level Watch observations parsed from #544 | **97** |
| Unknown-release observations | **2** |
| Unique Render deployments matched to SHA-bearing Watch observations | **72** |
| Exact-SHA, same-environment owner authorizations found before deployment | **5** |
| No matching pre-deployment authorization found in retrieved #448 comments | **67** |
| Pre-deployment revocations among the five authorization matches | **0** |

| Render trigger | Unique deployments |
|---|---:|
| `manual` | 23 |
| `api` | 38 |
| `service_updated` | 11 |
| **Total** | **72** |

All five pre-authorized SHA matches used Render trigger `manual`. SHA authorization and permission to use the controlled deployment path are separate controls.

## 2. Scope and matching method

- Retrieved 281 comments from Issue #448 and 63 comments from Issue #544.
- Retrieved Render deployment history for Production (`srv-dadn07eq1p3s73eccau0`) and Staging (`srv-dbm7dvc9v7es7393g70g`).
- Parsed 97 environment-level Watch observations. Ninety-five contained a 12-character live SHA; two contained `release is unknown`.
- Matched each SHA-bearing observation to the latest same-environment Render deployment at or before the observation whose full SHA began with that prefix. Deduplicated by environment plus Render deployment ID: 72 unique deployments.
- Classified authorization only when full 40-character SHA and environment matched and the authorization comment timestamp preceded the deployment timestamp.
- Checked matched authorization identifiers against revocation markers in #448. No revocation preceded any of the five corresponding deployments.

**Evidence limits:** “No authorization found” means no matching authorization was found in the retrieved #448 comments; it is not proof that no authorization existed in another channel. Render trigger categories do not identify the human actor. A 12-character Watch prefix is used only to match a candidate deployment; authorization classification uses the full SHA. No actor attribution or malicious intent is inferred.

## 3. Complete inventory — 72 unique matched deployments

All timestamps are UTC. The Watch run is linked from the first matched observation used for each row. “—” means no exact-SHA, same-environment, pre-deployment authorization was found in the retrieved #448 comments.

| # | Created UTC | Environment | Trigger | Full SHA | Render deployment ID | Watch run | Pre-deploy authorization |
|---:|---|---|---|---|---|---|---|
| 1 | 2026-11-10 14:22 | production | `manual` | `1e2606de3d9ac7035bffcb39cee6bc0eff486596` | `dep-dbpihb3bc2fs73aa5k5g` | [43026662971](https://github.com/13640226/VORNEQ/actions/runs/43026662971) | — |
| 2 | 2026-11-11 13:43 | production | `manual` | `500b2c094770465cc0d059c301fe3be0f3a5a87f` | `dep-dbq71vijnfac73ev2qrg` | [43045625930](https://github.com/13640226/VORNEQ/actions/runs/43045625930) | PROD-05 |
| 3 | 2026-11-11 19:57 | production | `manual` | `c7b6def2cbf5e7a8f481488f0daa0d011e9b7e63` | `dep-dbqch9mi0phs73c9k2u0` | [43092276136](https://github.com/13640226/VORNEQ/actions/runs/43092276136) | PR578-PRODUCTION-01 |
| 4 | 2026-11-12 03:01 | staging | `api` | `3f723533623df5c3f932ca44e1384da0c82fdebf` | `dep-dbqio0uc6qcc73ffbrcg` | [43148832363](https://github.com/13640226/VORNEQ/actions/runs/43148832363) | — |
| 5 | 2026-11-13 17:40 | staging | `api` | `8b28742979a7a286bf0b448e7996d1ea8099f8e5` | `dep-dbrkn03bc2fs73cci5sg` | [43486571433](https://github.com/13640226/VORNEQ/actions/runs/43486571433) | — |
| 6 | 2026-11-13 22:31 | staging | `api` | `0cb0c8dc939138aa196f44ea49e367d18fb08507` | `dep-dbrov9hsrm7s73eog7cg` | [43520602271](https://github.com/13640226/VORNEQ/actions/runs/43520602271) | — |
| 7 | 2026-11-14 02:01 | staging | `api` | `48c269549d8e38a0b6c7748c6225a9691726ae6a` | `dep-dbrs25brjlhs73cd8080` | [43550497261](https://github.com/13640226/VORNEQ/actions/runs/43550497261) | — |
| 8 | 2026-11-14 02:56 | production | `api` | `c0557e09619f3144208b062d72472d77f13cd6b9` | `dep-dbrsrjgn74is7386bsgg` | [43550497261](https://github.com/13640226/VORNEQ/actions/runs/43550497261) | — |
| 9 | 2026-11-14 05:50 | production | `api` | `a01154e7bd9d204fc39088208307e5a1a00ba4c8` | `dep-dbrvdcu7bikc73ffqnl0` | [43590072169](https://github.com/13640226/VORNEQ/actions/runs/43590072169) | — |
| 10 | 2026-11-14 05:53 | staging | `manual` | `a01154e7bd9d204fc39088208307e5a1a00ba4c8` | `dep-dbrvefafngtc73b9n3hg` | [43590072169](https://github.com/13640226/VORNEQ/actions/runs/43590072169) | — |
| 11 | 2026-11-14 20:06 | production | `service_updated` | `3236441923eb1a1ea5f78b83d747532c5bb8da99` | `dep-dbsbuk5g1s2s73eokujg` | [43647747786](https://github.com/13640226/VORNEQ/actions/runs/43647747786) | — |
| 12 | 2026-11-14 21:59 | staging | `api` | `6a873fcde8bfcf02c65077a9dd862e80f1ca218c` | `dep-dbsdjkuc6qcc738spbo0` | [43647747786](https://github.com/13640226/VORNEQ/actions/runs/43647747786) | — |
| 13 | 2026-11-15 09:25 | staging | `api` | `3a1ca4ef4636d07e7257e96c08458b0cde57657e` | `dep-dbsnl6jbc2fs73c2kkk0` | [43705977515](https://github.com/13640226/VORNEQ/actions/runs/43705977515) | — |
| 14 | 2026-11-15 09:32 | production | `api` | `3a1ca4ef4636d07e7257e96c08458b0cde57657e` | `dep-dbsnogu1egvs73ecddq0` | [43705977515](https://github.com/13640226/VORNEQ/actions/runs/43705977515) | — |
| 15 | 2026-11-15 15:54 | production | `manual` | `b135f266371959a26724ea77f6f8a9cac7a6ab42` | `dep-dbstbee1egvs73eqjrsg` | [43742568290](https://github.com/13640226/VORNEQ/actions/runs/43742568290) | — |
| 16 | 2026-11-15 22:27 | production | `api` | `37b2ce05ae59f984fd9181aa25395d098d24879f` | `dep-dbt33q6k1f9s73an6dmg` | [43771256642](https://github.com/13640226/VORNEQ/actions/runs/43771256642) | — |
| 17 | 2026-11-16 10:58 | staging | `manual` | `1b533a46c9e0c1eac219dbc8aa6a9a078304567b` | `dep-dbte3m7f3r2c73b0ocd0` | [43855909661](https://github.com/13640226/VORNEQ/actions/runs/43855909661) | C02-STAGING-20261116-01 |
| 18 | 2026-11-16 11:00 | production | `manual` | `1b533a46c9e0c1eac219dbc8aa6a9a078304567b` | `dep-dbte4q15efls73as6sig` | [43855909661](https://github.com/13640226/VORNEQ/actions/runs/43855909661) | — |
| 19 | 2026-11-16 12:39 | staging | `manual` | `94d67b354c2b0b4613349dddcd61464ef748b04b` | `dep-dbtfj00ae00c73d9n360` | [43965607423](https://github.com/13640226/VORNEQ/actions/runs/43965607423) | C02-STAGING-PR632-20261116-01 |
| 20 | 2026-11-16 21:42 | production | `manual` | `ce54f993c1d83ecd5d31fe377629f6ca0ae61e48` | `dep-dbtnhgd6e07s73akl24g` | [43965607423](https://github.com/13640226/VORNEQ/actions/runs/43965607423) | — |
| 21 | 2026-11-17 02:56 | production | `manual` | `c92882a39051aa611fc2ba483788077edf90ea31` | `dep-dbts4sm7bikc73fis17g` | [44017486066](https://github.com/13640226/VORNEQ/actions/runs/44017486066) | — |
| 22 | 2026-11-17 13:45 | production | `api` | `6170bc46b9bd798b9828ebde14847f7230d93aaf` | `dep-dbu5l3gjo6nc73895jm0` | [44102423137](https://github.com/13640226/VORNEQ/actions/runs/44102423137) | — |
| 23 | 2026-11-17 21:13 | staging | `service_updated` | `0f3eb4b4841d03c7eb71722fbeca28cc6fda2e05` | `dep-dbuc6nvf3r2c73akhft0` | [44194119735](https://github.com/13640226/VORNEQ/actions/runs/44194119735) | — |
| 24 | 2026-11-17 22:33 | production | `manual` | `1f735d8a48e53e3d39028dadd16909741b3d2a89` | `dep-dbudcj0m7kps73c2u8ag` | [44194119735](https://github.com/13640226/VORNEQ/actions/runs/44194119735) | — |
| 25 | 2026-11-18 02:38 | production | `api` | `e8796d11c5c89644081d2209a95166e405463ecd` | `dep-dbugvb49v7es738hnr4g` | [44236366965](https://github.com/13640226/VORNEQ/actions/runs/44236366965) | — |
| 26 | 2026-11-18 17:08 | production | `api` | `3de4f9fa2b3a11fd13ba3fd476fa1265481cbbba` | `dep-dbutn32fngtc739q7400` | [44406395433](https://github.com/13640226/VORNEQ/actions/runs/44406395433) | — |
| 27 | 2026-11-18 20:32 | staging | `api` | `849d5ca3e7b20ef7d00a98f019fbd48494251c51` | `dep-dbv0mr0m7kps739sqva0` | [44406395433](https://github.com/13640226/VORNEQ/actions/runs/44406395433) | — |
| 28 | 2026-11-18 22:52 | staging | `api` | `3c24668cf7eb55c4bb84276a21b5963a815f5ead` | `dep-dbv2ofijnfac73ce5tqg` | [44451300936](https://github.com/13640226/VORNEQ/actions/runs/44451300936) | — |
| 29 | 2026-11-19 01:14 | production | `api` | `e074f8b6949f041329f81d00e13893e02c7ba6e1` | `dep-dbv4qtutlv9c73fqdpfg` | [44451300936](https://github.com/13640226/VORNEQ/actions/runs/44451300936) | — |
| 30 | 2026-11-19 12:40 | staging | `api` | `f6b44d49f81aac538f90b03522413e35c3ed7b47` | `dep-dbvesms9v7es739hbj30` | [44529431627](https://github.com/13640226/VORNEQ/actions/runs/44529431627) | — |
| 31 | 2026-11-19 17:31 | production | `api` | `28672758efdc5fd7a7d49a23fc443eba9a4a7d02` | `dep-dbvj4q6c6qcc739jqbt0` | [44619432776](https://github.com/13640226/VORNEQ/actions/runs/44619432776) | — |
| 32 | 2026-11-19 20:06 | staging | `api` | `fcab203983b73541cd5acaeacc77a36fb142ade4` | `dep-dbvldeo8v5cc73b1i6qg` | [44619432776](https://github.com/13640226/VORNEQ/actions/runs/44619432776) | — |
| 33 | 2026-11-20 02:46 | staging | `service_updated` | `04739439210350814f9c7e7ffcc3218235296a14` | `dep-dbvr8qifngtc73a7urvg` | [44666091930](https://github.com/13640226/VORNEQ/actions/runs/44666091930) | — |
| 34 | 2026-11-20 04:52 | staging | `api` | `1bcdb92d0f8114317894c774598450973e0479d5` | `dep-dbvt4an40ujc73epuf30` | [44730499169](https://github.com/13640226/VORNEQ/actions/runs/44730499169) | — |
| 35 | 2026-11-20 19:13 | staging | `service_updated` | `10563f4f21b9a2ffd9500b33fda269b6b88ec409` | `dep-dc09nhek1f9s7388mgrg` | [44809503673](https://github.com/13640226/VORNEQ/actions/runs/44809503673) | — |
| 36 | 2026-11-21 21:38 | production | `service_updated` | `c09c1ab597bd2d4b9ff6d316279a0d6acdadb6be` | `dep-dc10us1ksfps73ffrma0` | [44959698442](https://github.com/13640226/VORNEQ/actions/runs/44959698442) | — |
| 37 | 2026-11-22 20:03 | production | `api` | `5975b08ef051971143f695af3c71202cc5217f54` | `dep-dc1kl959fdbs73b47480` | [45068921444](https://github.com/13640226/VORNEQ/actions/runs/45068921444) | — |
| 38 | 2026-11-22 20:46 | staging | `service_updated` | `d77c2e651dee2fe661e68513daa843c53c6411d5` | `dep-dc1l99t9fdbs73b5rt10` | [45068921444](https://github.com/13640226/VORNEQ/actions/runs/45068921444) | — |
| 39 | 2026-11-22 22:54 | staging | `manual` | `22a805a19596100dbd8d7c23bc3a75f489f719ba` | `dep-dc1n58pksfps739c4osg` | [45081059417](https://github.com/13640226/VORNEQ/actions/runs/45081059417) | FIX-692-STAGING-01 |
| 40 | 2026-11-23 05:58 | production | `manual` | `32c29b578143655a299a364e18eb51fc119fa6c2` | `dep-dc1tc0ff3r2c73dnivbg` | [45122042036](https://github.com/13640226/VORNEQ/actions/runs/45122042036) | — |
| 41 | 2026-11-23 07:39 | production | `manual` | `8202b10be4bed1e58111f842d64bf19f6f7fb7f0` | `dep-dc1urhutlv9c73d6gag0` | [45137755678](https://github.com/13640226/VORNEQ/actions/runs/45137755678) | — |
| 42 | 2026-11-23 11:38 | production | `service_updated` | `18793411bdd1e99583e7de9ca1eeb2f995506807` | `dep-dc22bemtlv9c73dfl1f0` | [45175487181](https://github.com/13640226/VORNEQ/actions/runs/45175487181) | — |
| 43 | 2026-11-24 00:05 | staging | `api` | `1028ac7306ef751da4cdab74a1cc08342bc793d8` | `dep-dc2d9mjrjlhs73cc6260` | [45300259439](https://github.com/13640226/VORNEQ/actions/runs/45300259439) | — |
| 44 | 2026-11-24 00:08 | production | `api` | `1028ac7306ef751da4cdab74a1cc08342bc793d8` | `dep-dc2darei0phs73agpjb0` | [45300259439](https://github.com/13640226/VORNEQ/actions/runs/45300259439) | — |
| 45 | 2026-11-24 08:17 | staging | `service_updated` | `b761e3012e760ea0fcc3de7e297402cec853cbc9` | `dep-dc2kgdss728c73asg020` | [45379139226](https://github.com/13640226/VORNEQ/actions/runs/45379139226) | — |
| 46 | 2026-11-24 08:21 | production | `service_updated` | `b761e3012e760ea0fcc3de7e297402cec853cbc9` | `dep-dc2khsmtlv9c738dktj0` | [45379139226](https://github.com/13640226/VORNEQ/actions/runs/45379139226) | — |
| 47 | 2026-11-24 20:25 | staging | `api` | `9541cd04e3f13ea538b51f4d81d1d42ce0041fba` | `dep-dc2v5lmtlv9c738re4pg` | [45488359150](https://github.com/13640226/VORNEQ/actions/runs/45488359150) | — |
| 48 | 2026-11-24 20:27 | production | `manual` | `9541cd04e3f13ea538b51f4d81d1d42ce0041fba` | `dep-dc2v6ds9v7es73eth3a0` | [45488359150](https://github.com/13640226/VORNEQ/actions/runs/45488359150) | — |
| 49 | 2026-11-26 06:08 | staging | `api` | `e153d180504bf38d4615bb1709a7d5e9537d4450` | `dep-dc3spqgu01pc73bc7ub0` | [45792554789](https://github.com/13640226/VORNEQ/actions/runs/45792554789) | — |
| 50 | 2026-11-26 06:11 | production | `api` | `e153d180504bf38d4615bb1709a7d5e9537d4450` | `dep-dc3squd6e07s73dg31og` | [45792554789](https://github.com/13640226/VORNEQ/actions/runs/45792554789) | — |
| 51 | 2026-11-26 17:41 | staging | `api` | `5fb18458fba17c00128bc6c1534565507b9c6a32` | `dep-dc46udmc6qcc73cmaai0` | [45884917296](https://github.com/13640226/VORNEQ/actions/runs/45884917296) | — |
| 52 | 2026-11-26 19:19 | production | `api` | `5fb18458fba17c00128bc6c1534565507b9c6a32` | `dep-dc48ck97lnhs73fmjvag` | [45884917296](https://github.com/13640226/VORNEQ/actions/runs/45884917296) | — |
| 53 | 2026-11-27 01:21 | staging | `api` | `befd7ea27162944f13276c0bc90401bbf7193089` | `dep-dc4dm2ec6qcc73d8n7m0` | [45930724829](https://github.com/13640226/VORNEQ/actions/runs/45930724829) | — |
| 54 | 2026-11-27 01:23 | production | `api` | `befd7ea27162944f13276c0bc90401bbf7193089` | `dep-dc4dn9k9v7es73ekres0` | [45930724829](https://github.com/13640226/VORNEQ/actions/runs/45930724829) | — |
| 55 | 2026-11-27 03:09 | staging | `api` | `d14d178e6bc65de7220a8e7b920747ae0c23d677` | `dep-dc4f8vd6e07s73f2rb0g` | [45940660134](https://github.com/13640226/VORNEQ/actions/runs/45940660134) | — |
| 56 | 2026-11-27 03:13 | production | `api` | `d14d178e6bc65de7220a8e7b920747ae0c23d677` | `dep-dc4fapec6qcc73ddjte0` | [45940660134](https://github.com/13640226/VORNEQ/actions/runs/45940660134) | — |
| 57 | 2026-11-28 10:20 | staging | `api` | `5b69d2fc8828c3752c7bacb38a7badeaea9ebb82` | `dep-dc5allm1egvs73b81aqg` | [46147221284](https://github.com/13640226/VORNEQ/actions/runs/46147221284) | — |
| 58 | 2026-11-28 13:40 | production | `service_updated` | `5b69d2fc8828c3752c7bacb38a7badeaea9ebb82` | `dep-dc5djqmc6qcc738mktp0` | [46157465510](https://github.com/13640226/VORNEQ/actions/runs/46157465510) | — |
| 59 | 2026-12-06 23:31 | staging | `manual` | `c187f495818febda26ffd335f8c4b5783cdefa9f` | `dep-dcav0gt9el5s73arlsg0` | [47731738083](https://github.com/13640226/VORNEQ/actions/runs/47731738083) | — |
| 60 | 2026-12-06 23:33 | production | `manual` | `c187f495818febda26ffd335f8c4b5783cdefa9f` | `dep-dcav1gjrjlhs73bddptg` | [47731738083](https://github.com/13640226/VORNEQ/actions/runs/47731738083) | — |
| 61 | 2026-12-07 20:37 | staging | `api` | `26de49423cdb021c125f121661d384711b154273` | `dep-dcbhhutg1s2s73d0jldg` | [47966882097](https://github.com/13640226/VORNEQ/actions/runs/47966882097) | — |
| 62 | 2026-12-10 04:20 | staging | `api` | `923addbd876516a6a224545601aa03d350896477` | `dep-dcd2h0942hec738s9uvg` | [48612016659](https://github.com/13640226/VORNEQ/actions/runs/48612016659) | — |
| 63 | 2026-12-10 05:25 | production | `manual` | `923addbd876516a6a224545601aa03d350896477` | `dep-dcd3fgs0916s73b80vug` | [48612016659](https://github.com/13640226/VORNEQ/actions/runs/48612016659) | — |
| 64 | 2026-12-12 00:54 | staging | `manual` | `941cb5c8548f32d2b38c3ad2053fe3e31161cef4` | `dep-dce9mhdbedkc73eoq90g` | [48924597214](https://github.com/13640226/VORNEQ/actions/runs/48924597214) | — |
| 65 | 2026-12-12 01:02 | production | `manual` | `941cb5c8548f32d2b38c3ad2053fe3e31161cef4` | `dep-dce9qcmgekts73b4en1g` | [48924597214](https://github.com/13640226/VORNEQ/actions/runs/48924597214) | — |
| 66 | 2026-12-13 08:15 | staging | `manual` | `39dcbf4e3b0b514b97476b69b72017331614732d` | `dep-dcf589mtlv9c73cem830` | [49087769908](https://github.com/13640226/VORNEQ/actions/runs/49087769908) | — |
| 67 | 2026-12-13 16:35 | staging | `manual` | `3a4a5a6c51ff3bb4f7db89aca477eedd4d681e54` | `dep-dcfcieegekts73al6fm0` | [49187884302](https://github.com/13640226/VORNEQ/actions/runs/49187884302) | — |
| 68 | 2026-12-13 16:38 | production | `manual` | `3a4a5a6c51ff3bb4f7db89aca477eedd4d681e54` | `dep-dcfcjqom7kps73dv58cg` | [49187884302](https://github.com/13640226/VORNEQ/actions/runs/49187884302) | — |
| 69 | 2026-12-14 14:31 | staging | `api` | `aa73f28a9ec55e8fd617cd4ec43202a3bb2b2290` | `dep-dcfvrmks728c73ent9t0` | [49324156084](https://github.com/13640226/VORNEQ/actions/runs/49324156084) | — |
| 70 | 2026-12-14 17:00 | staging | `service_updated` | `01c43dc93239ef918eb90d8d453df0eb3b9a2efd` | `dep-dcg215bncjis73ejeqq0` | [49542049529](https://github.com/13640226/VORNEQ/actions/runs/49542049529) | — |
| 71 | 2026-12-16 01:41 | staging | `api` | `579856048e86c8fe462f3fccac185f8c83262309` | `dep-dcguoi8u01pc73fdfr2g` | [49708703304](https://github.com/13640226/VORNEQ/actions/runs/49708703304) | — |
| 72 | 2026-12-16 01:42 | production | `api` | `579856048e86c8fe462f3fccac185f8c83262309` | `dep-dcgup6eq1p3s73fi60og` | [49708703304](https://github.com/13640226/VORNEQ/actions/runs/49708703304) | — |

## 4. Five pre-authorized SHA deployments

| Environment | Authorization ID | Authorization UTC | Render deployment ID | Deployment UTC | Trigger |
|---|---|---|---|---|---|
| production | `PROD-05` | 2026-11-11 13:33:46 | `dep-dbq71vijnfac73ev2qrg` | 2026-11-11 13:43 | `manual` |
| production | `PR578-PRODUCTION-01` | 2026-11-11 19:50:51 | `dep-dbqch9mi0phs73c9k2u0` | 2026-11-11 19:57 | `manual` |
| staging | `C02-STAGING-20261116-01` | 2026-11-16 10:56:54 | `dep-dbte3m7f3r2c73b0ocd0` | 2026-11-16 10:58 | `manual` |
| staging | `C02-STAGING-PR632-20261116-01` | 2026-11-16 12:38:12 | `dep-dbtfj00ae00c73d9n360` | 2026-11-16 12:39 | `manual` |
| staging | `FIX-692-STAGING-01` | 2026-11-22 22:52:14 | `dep-dc1n58pksfps739c4osg` | 2026-11-22 22:54 | `manual` |

**Interpretation:** these are not “unauthorized SHA” cases. They are SHA-authorized deployments executed through a manual trigger rather than the controlled `deploy_hook` route. This is a deployment-path deviation.

## 5. Two unknown-release observations

| Observation UTC | Environment | Watch run | #544 comment |
|---|---|---|---|
| 2026-11-27 21:57:31 | Staging | [46073578687](https://github.com/13640226/VORNEQ/actions/runs/46073578687) | [7228903263](https://github.com/13640226/VORNEQ/issues/544#issuecomment-7228903263) |
| 2026-11-28 12:58:00 | Production | [46147221284](https://github.com/13640226/VORNEQ/actions/runs/46147221284) | [7239591813](https://github.com/13640226/VORNEQ/issues/544#issuecomment-7239591813) |

Watch reported `release is unknown` in both cases. This establishes that Watch could not determine the live release; it does not identify whether the underlying failure was timeout, connectivity, non-success HTTP status, invalid JSON, or another health-fetch problem. Both root causes remain unresolved without request-level diagnostics.

## 6. Preflight evidence — already-live SHA rejection

### Production — 2026-11-11

- Authorized SHA: `c7b6def2cbf5e7a8f481488f0daa0d011e9b7e63` (`PR578-PRODUCTION-01`).
- Render manual deployment: `dep-dbqch9mi0phs73c9k2u0`, created at 19:57:26 UTC.
- Formal Deploy/Preflight run: [43092276136](https://github.com/13640226/VORNEQ/actions/runs/43092276136).
- Recorded fail-closed result: `DENY (fail-closed): sha is already live in production; nothing to deploy`.
- Watch recorded the drift observation at 19:59:41 UTC.

### Staging — 2026-11-22

- Authorized SHA: `22a805a19596100dbd8d7c23bc3a75f489f719ba` (`FIX-692-STAGING-01`).
- Render manual deployment: `dep-dc1n58pksfps739c4osg`, created at 22:54:27 UTC.
- Formal Deploy/Preflight run: [45081059417](https://github.com/13640226/VORNEQ/actions/runs/45081059417).
- Recorded fail-closed result: `DENY (fail-closed): sha is already live in staging; nothing to deploy`.
- Watch recorded the drift observation at 23:03:07 UTC.

These Preflight denials show the guard rejecting a duplicate attempt after the SHA was already live. They do not establish who initiated the preceding Render deployment.

## 7. Positive control — return to Deploy Hook path

### 2026-12-16 — SHA `2ed702b9bf83f570f93b19a83a2ad8a9323f89a8`

Retrieved records show same-SHA owner authorization for each environment, Render trigger `deploy_hook`, and successful formal Deploy runs:

| Environment | Authorization UTC | Deploy run | Watch run |
|---|---|---|---|
| Staging | 2026-12-16 03:18:20 | [49708960305](https://github.com/13640226/VORNEQ/actions/runs/49708960305) | [49709656363](https://github.com/13640226/VORNEQ/actions/runs/49709656363) |
| Production | 2026-12-16 03:21:37 | [49709373631](https://github.com/13640226/VORNEQ/actions/runs/49709373631) | [49709656363](https://github.com/13640226/VORNEQ/actions/runs/49709656363) |

### 2026-12-18 — SHA `3433d28ee26e28ea5cf47db33df734b616c8d089`

Retrieved records show same-SHA owner authorization for both environments, Render trigger `deploy_hook`, successful formal Deploy runs, and a subsequent Watch run with its alert step skipped (consistent with no changed drift state):

| Environment | Authorization UTC | Deploy run | Watch run |
|---|---|---|---|
| Staging | 2026-12-18 04:07:41 | [50222587237](https://github.com/13640226/VORNEQ/actions/runs/50222587237) | [50223385117](https://github.com/13640226/VORNEQ/actions/runs/50223385117) |
| Production | 2026-12-18 04:13:32 | [50223116322](https://github.com/13640226/VORNEQ/actions/runs/50223116322) | [50223385117](https://github.com/13640226/VORNEQ/actions/runs/50223385117) |

These two chains are positive comparison evidence for the intended controlled path. They do not retroactively resolve earlier off-path deployments or the two unknown-release observations.

## 8. Root-cause assessment

1. **Off-path deployment triggers are evidenced.** The 72 matched deployments consist of 23 `manual`, 38 `api`, and 11 `service_updated` triggers. None of the 72 matched records used `deploy_hook`.
2. **Five deployments had prior SHA authorization but used a manual trigger.** This is a gap between authorization of the artifact and enforcement of the permitted execution path.
3. **For 67 deployments, no exact-SHA, same-environment, pre-deployment authorization was found in the retrieved #448 comments.** This is a bounded evidence statement, not attribution to an unknown or malicious actor.
4. **Revocation is not supported as the cause** for the five authorized-SHA cases: no matching pre-deployment revocation was found.
5. **Watch reference semantics are a separate issue.** The Watch baseline is derived from the latest successful GitHub Deployment for the environment, not directly from the latest valid owner authorization and revocation state. Alert wording can blur “different from controlled-deployment baseline” with “no SHA authorization exists.”
6. **Unknown-release observability is insufficient.** Two unknown values were surfaced, but the underlying fetch/parse failure mode is not retained in the evidence reviewed here.
7. **The 16 and 18 December deploy_hook chains show subsequent controlled-path operation.** They are positive controls, not proof that earlier events were resolved.

## 9. Disposition

| Item | Disposition |
|---|---|
| Issue #448 | Remains OPEN |
| Issue #544 | Remains OPEN |
| 72 matched deployment inventory | Reconciled in this document |
| Two Unknown-release root causes | UNRESOLVED |
| Human actor attribution | NOT ESTABLISHED |
| Release Gate | UNCHANGED |
| Deploy / release authorization | NOT GRANTED |
| Issue closure | NOT REQUESTED |

## 10. Read-only and change assurance

This reconciliation is based on retrieved GitHub comments and Render deployment records. No deployment, workflow dispatch/rerun, code edit, workflow edit, Render configuration change, environment-variable change, database operation, Release Gate change, issue edit, or issue closure is part of this document. Posting a later evidence comment to #544 remains a separate action.

## 11. Primary evidence links

- [Issue #448](https://github.com/13640226/VORNEQ/issues/448)
- [Issue #544](https://github.com/13640226/VORNEQ/issues/544)
- [Deploy workflow](https://github.com/13640226/VORNEQ/blob/main/.github/workflows/deploy.yml)
- [Deploy Watch workflow](https://github.com/13640226/VORNEQ/blob/main/.github/workflows/deploy-watch.yml)
- [Deploy control source](https://github.com/13640226/VORNEQ/blob/main/scripts/deploy_control.py)
- [Deploy Watch alert source](https://github.com/13640226/VORNEQ/blob/main/scripts/deploy_watch_alert.py)
- [Deploy Watch tests](https://github.com/13640226/VORNEQ/blob/main/config/tests/test_deploy_watch_alert.py)

---

*End of evidence reconciliation. No operational authorization is implied.*
