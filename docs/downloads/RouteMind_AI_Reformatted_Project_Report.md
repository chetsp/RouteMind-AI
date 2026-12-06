# RouteMind AI: Conversational Freight Planning with Verifiable Routes and Cited Evidence

**Final project report | December 5, 2026 (checkpoint version reformatted from the supplied technical document, November 14, 2026)**

**Chetana Patel** — cpatel9@gmu.edu  
**Dilara Siraeva** — dsiraeva@gmu.edu  
**Minh N Phan** — mphan20@gmu.edu  

**Status note:** Team contacts and roles are confirmed. Final offline results are in 3.4.2 and live Gemini and Ragas results in 3.4.3, and the human review in 3.4.4.

## 1. Project Description and Motivation

This report reorganizes the supplied technical document, RouteMind_AI_Technical_Document (1).pdf, into the course’s required structure. Its implemented architecture, algorithms, dataset counts, evidence safeguards and limitations are retained below. The attachment describes baseline 5d65e20; later evaluation tools are identified separately so an implemented runner is not confused with a completed live experiment.

RouteMind AI targets decision support for a single scheduled ground-freight shipment. A planner describes the origin, destination, pallet quantity, budget, delivery timing and cargo-handling needs in everyday language. The application asks for missing details, compares up to three feasible routes and explains cost, arrival and transfer trade-offs. Users can revise a request conversationally and ask carrier-policy questions with source citations.

The motivating problem is that a low price alone does not establish suitability: a service must also have sufficient capacity, practical connections and explicit handling eligibility. A shipment requirement may change during planning, requiring the options to be reconsidered without losing previously accepted constraints. Descriptive carrier information can be difficult to match to a customer’s wording and may omit important conditions. These are plausible workflow challenges motivating the prototype; the team has not yet measured real organizational time savings or financial impact.

For example, the supplied synthetic fixture moves 15 fragile pallets from Fremont to Austin under $4,000. One verified route through Phoenix costs $2,100; a direct service costs $3,400 and arrives eight hours earlier relative to the same scenario start. The application exposes the trade-off while leaving the final choice to the planner. The figures are illustrative rather than live quotes.

The design separates two kinds of evidence. SQL records and a deterministic optimizer establish operational facts such as price, capacity, timing and eligibility. Retrieval-augmented generation (RAG) supplies relevant document passages for policy questions and supporting explanations; it is not required to calculate routes and is not the only possible document-search method. The project’s contribution is an integrated, auditable application and comparative evaluation, not a new routing or embedding algorithm.

Research questions: (RQ1) Does hybrid semantic/keyword retrieval improve useful evidence retrieval over BM25 alone on independently phrased policy questions? (RQ2) Does typed LLM extraction improve requirement interpretation and clarification compared with rules on the same requests? (RQ3) How well do evidence checks, cited passages and abstention support policy-answer quality without changing SQL route eligibility? A negative or mixed result is a valid outcome.

Scope is road freight by truck, one shipment and at most three scheduled legs. Live rates, dispatch, booking, capacity reservations, air/rail/ocean transport and fleet-wide optimization are excluded. The current prototype uses a fixed November 1–7, 2026 schedule, not a rolling live transport network.

## 2. Related Work

Lewis et al. (2020), Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks [1]. The paper combines a pretrained sequence-to-sequence model with a dense index of external passages for knowledge-intensive NLP tasks. Retrieved passages condition the generated output, connecting parametric model knowledge with non-parametric memory. RouteMind reuses pretrained models and a small hybrid document index rather than training the paper’s jointly optimized RAG architecture. It also separates document interpretation from deterministic route verification, so generated text cannot establish operational eligibility or invent route prices.

Reimers and Gurevych (2019), Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks [2]. The authors develop sentence representations using siamese/triplet network structures so that semantic similarity can be computed efficiently with cosine similarity. They evaluate the representations on semantic textual similarity and transfer tasks. RouteMind uses an off-the-shelf MiniLM sentence-embedding model for local retrieval rather than training a new Sentence-BERT model or claiming to reproduce its benchmark results. Our evaluation instead examines whether semantic similarity, combined with BM25, retrieves useful freight-policy evidence and where exact keyword matching remains stronger.

Es, James, Espinosa Anke and Schockaert (2024), RAGAs: Automated Evaluation of Retrieval Augmented Generation [3]. RAGAs introduces reference-free evaluation of retrieval-augmented systems across retrieved context and generated-answer quality. It uses automated metrics to support evaluation when exhaustive human reference answers are unavailable. RouteMind has an optional Ragas adapter for faithfulness, context precision without reference and a binary relevance critic, complemented by deterministic route checks, graded rubric scoring and a two-reviewer human review. Unlike an automated-only quality claim, we disclose judge bias, missing scores and the fact that verbatim quotation can make faithfulness high even when an answer is incomplete or irrelevant.

## 3. Project Plan

### 3.1 Dataset(s)

| Dataset | Access / status | Use |
| --- | --- | --- |
| Synthetic transportation network: 18 hubs, 10 fictional carriers, 180 scheduled services, 40 capability flags | Available in app/seed.py; fixed random seed and handcrafted fixtures | Check capacity, schedules, transfer rules, costs, capabilities and reliability thresholds. |
| 58 short passages: 50 carrier sections, 4 handling notes, 4 generic planning cases | Available in the repository; authored synthetic text | Document retrieval, policy Q&A and evidence-quality tests. Five carrier sections are near-duplicates. |
| 100 planning regressions; 60 retrieval queries; 16 earlier NLP paraphrases | Available as JSON in evaluations/ | Known-result checks and comparisons of dense, BM25, hybrid and token-coverage ranking. |
| Quality suite: 64 NLP cases and 50 policy questions | Available in evaluations/quality/cases.json; 32/32 NLP and 25/25 policy development/test splits | Micro entity metrics, clarification checks, policy retrieval and evidence-gate proxies. |
| New sets: 48 hard and 30 fresh requests, 30 exact/paraphrased question pairs (RQ1), 18 policy questions (RQ3) | Collected in evaluations/; written by one member, labels reviewed by another, frozen with SHA256 hashes | Parser coverage of typos, places, casual phrasing, relative times and follow-ups; paraphrase robustness; evidence-gate analysis. |

Existing operational data is generated or authored by the project, not obtained from a real carrier or customer. Familiar US location names do not make the services real. Access to the existing synthetic corpus and labels is confirmed; access to private contracts, real shipment records or licensed carrier APIs is neither required nor assumed. The pretrained all-MiniLM-L6-v2 model is a public model artifact [4], not a freight dataset or a model trained by the team.

The new sets were written by one member, and a second member reviewed their labels before the live runs. They were frozen on December 3 (evaluations/FROZEN.sha256). They have no development/test split: the hard request set guided parser development and the first run of the fresh set exposed further gap categories, so both are reported as coverage sets, not held-out tests (3.4.2). The original template splits (32/32 NLP, 25/25 policy) remain the held-out test for the live runs. No new corpus passages or public carrier documents were added.

Current labels are synthetic, templates overlap and test labels are visible in the repository. These limitations prevent claims of general operational accuracy. Planning cases are generic notes, not detailed historical shipments. Customer-email ingestion and live external data remain deferred.

### 3.2 Implementation

#### 3.2.1 Architecture and workflow

The implemented planning flow is browser → FastAPI → LangGraph parse → validate/clarify → retrieve → optimize → verify → explain → persist and return. The interface includes Shipment planner, Carrier policies and the read-only Data explorer. The following architecture figure is reproduced from the uploaded technical document rather than implying a new graph feature.

![Figure 1. Architecture reproduced from the uploaded technical document (baseline 5d65e20). Language/document interpretation and SQL-verified route decisions remain separate.](RouteMind_AI_Report_Architecture.png)

| Software / component | Implemented responsibility | Future work / boundary |
| --- | --- | --- |
| Python 3.12; FastAPI; Pydantic | Typed request validation, API endpoints and static frontend | No production user login or tenant authorization. |
| PydanticAI; optional Gemini/OpenAI | Typed requirement extraction and policy-passage selection | Live runs use gemini-3.5-flash-lite; results in 3.4.3. |
| LangGraph; SQLite checkpoints | Stateful parsing, validation, retrieval, search, verification and explanation | Clarifications reinvoke saved state; no automatic mid-node crash replay. |
| SQLAlchemy; PostgreSQL / SQLite | Authoritative schedules, prices, capacities, capabilities and saved request state | Combined schedules and JSON plans simplify the MVP schema. |
| MiniLM / ONNX; ChromaDB; BM25; RRF | Local embeddings, semantic/keyword retrieval and rank fusion | Token-coverage reranker exists; a cross-encoder does not. |
| pytest; browser scripts; Docker Compose; CI | Correctness checks, reproducible operation and workflow testing | These do not establish operational reliability or real carrier suitability. |

The rules parser normalizes quantities, currency, hub aliases and supported cargo terms. Optional model fields default to null so omitted values do not erase accepted requirements; structured controls override extraction. Clarification preserves the request/thread and accepted fields. A revision creates a child request with its own ID, links to its parent and compares against a verified baseline, keeping earlier results unchanged.

#### 3.2.2 Deterministic routing and verification

The optimizer recursively enumerates acyclic scheduled paths with at most three legs. Each expansion checks continuity/cycles, pallet capacity, required SQL capability flags, minimum per-carrier reliability, ready/connection times, deadline, stops and accumulated cost. Costs use integer USD cents; timestamps require timezones and are normalized to UTC. The supported capability flags are fragile, secure, refrigerated and hazmat; pharmaceutical certification and numeric temperature ranges are not modeled.

Cheapest ranks by cost then arrival; fastest ranks by arrival then cost, with documented handling/direct-route preference rules and stable schedule-ID tie breaks. No dominance pruning is used because it can discard requested alternatives. verify_plan independently reloads schedules and recomputes the entire result against SQL. Rejection counts are rejected search transitions, not separate routes or a minimal infeasibility proof; carrier on-time rates are never multiplied into an invented route probability.

Verified what-if options change one supported constraint and re-run search/verification. The user chooses whether to apply a suggestion; capacity, capability and reliability requirements are not silently relaxed. Routes are simulated trucking services between hubs, not exact highway navigation or freight bookings.

#### 3.2.3 Hybrid RAG and carrier-policy safeguards

Short authored passages are embedded with checksum-verified ONNX all-MiniLM-L6-v2 into 384-dimensional vectors stored in ChromaDB. Dense cosine-similarity ranking and application-side BM25 are merged with reciprocal rank fusion, score(d) = sum[1 / (60 + rank(d))]. The app can compare dense, BM25, hybrid and token-coverage reranking, but does not claim the latter is a learned cross-encoder. In auto mode, an explicitly reported hash-vector fallback supports offline operation; strict MiniLM mode fails if the learned model cannot load.

Evidence assessment requires meaningful content-term overlap or learned cosine similarity of at least 0.55. This is an uncalibrated relevance heuristic, not confidence or proof of completeness. The value 0.55 was chosen by hand when the gate was built (baseline 5d65e20) and was not tuned on data; 3.4.2 shows how it behaves. Optional document_reviews metadata groups revisions of one passage, excludes future/expired sources and checks reviewed capability claims against SQL. Undated sources retain unknown freshness. General prose conflicts can be flagged by the configured model with exact source quotations; they require review and are not automatically resolved.

Policy questions can scope up to two carriers. A typed reader selects quotations and unanswered parts, and the API validates source IDs and exact text before displaying full paragraphs. States distinguish answered, not_documented, related_documents, insufficient_evidence and conflicting_evidence. Missing/conflicting/unverifiable evidence prevents an approved policy answer; it does not become an eligibility approval or a negative carrier policy. Planning can continue with verified SQL records while suppressing unsupported prose claims.

The current corpus is already short; there is no general PDF upload/chunking pipeline. Text changes require a restart to refresh loaded documents and embeddings; review metadata is read at assessment time. Collections are separated by embedding version. These scope limits from the attachment are preserved.

#### 3.2.4 Persistence, interfaces and operation

SQL tables cover hubs, carriers, carrier_capabilities, combined schedules/rates, shipment_requests, documents and document_reviews. Plans and leg details are stored within JSON request snapshots rather than separate normalized plan tables. The explorer allows bounded literal search/pagination of reference tables and actual stored vectors; it excludes shipment conversations and arbitrary SQL. Policy questions are independent and are not saved in shipment history. No authenticated user-level audit trail is implemented.

| Interface | Purpose | State / limit |
| --- | --- | --- |
| POST /api/v1/plans; /{id}/clarify; /{id}/revise | Create, clarify or revise shipment planning requests | completed, needs_clarification, no_route or error. |
| GET /api/v1/plans/{id}; /{id}/alternatives | Read persisted results and up to three ranked options | Read access is not protected by tenant authorization. |
| POST /api/v1/policies/questions | Read carrier documents with optional two-carrier scope | Exact citations and explicit abstention/review states. |
| GET /api/v1/explorer and its table/vector routes | Read-only reference data and the active Chroma collection | Allowlist; bounded paging; no document-editing API. |
| GET /api/v1/hubs; /health; browser /docs | Hub choices, readiness and interactive API documentation | Demo readiness is not production service certification. |

Docker Compose runs PostgreSQL and a non-root API with retained SQL/evidence/checkpoint data. Native development can use SQLite; one API worker is supported. Environment variables choose the provider/model, provider-specific key, database, data directory and embedding backend. Native startup does not automatically load .env. Credentials stay outside source control. Existing protections include 16 KiB POST limits, 30 POSTs/minute/IP in-process limits, CORS allowlists, parameterized SQL and redacted HTTP errors; production authentication, migrations, least-privilege DB roles, distributed coordination and retention management remain future work.

#### 3.2.5 Remaining implementation and design choices

The original technical document’s deterministic route explanations, custom responsive frontend, bounded exhaustive search and simplified schema remain intentional choices. They replace the proposal’s LLM numerical explanations, Streamlit UI, dominance-pruned search and more normalized schema without removing the core user flow. An optional Ragas adapter, paired parser comparison and independent reviewer pack were subsequently added after baseline 5d65e20; this updates the attachment’s older “Ragas not implemented” statement. Live Ragas scores are reported in 3.4.3.

Of the work that remained at the checkpoint, the new examples, the controlled model and judge comparisons, the review packs and the human ratings are complete. Cross-encoder deployment, public real-time feeds, customer-email ingestion, fleet/multimodal optimization and production hardening are deferred. No model training or autonomous carrier mutation is proposed for this final scope.

### 3.3 Resources

| Resource | Requirement / estimate | Availability |
| --- | --- | --- |
| CPU and memory | Planning estimate: a 4-logical-core machine with 8 GB RAM; serialize model/judge calls | Existing cloud workspace and prior CPU-only application/test execution are verified; future exclusive quotas and each member’s hardware are not confirmed. |
| Storage | Plan for about 10 GB free for environments, container images, cached weights and reports | Repository and sample data are accessible; this is a planning allowance, not measured peak consumption. |
| GPU / ORC Hopper | No GPU needed for the baseline: small local embeddings and deterministic routing; no training | Hopper access/allocation has not been confirmed and is not assumed. It is optional only if a later experiment requires acceleration. |
| Hosted LLM / judge | Gemini API: extraction and policy reading (gemini-3.5-flash-lite), judge (gemini-3.1-pro-preview), embeddings (gemini-embedding-001) | One paid key held locally by the member running the live experiments, funded by Google AI Ultra monthly API credits; never committed. |
| Human review | 10 outcomes per reviewer, 5 shared; independent scoring | Two reviewers, Minh and Dilara. |

The live runs made about 190 extraction and policy-reading calls and roughly 400 judge calls (Ragas issues several judge calls per answer and context). Calls were serial, with one retry, timeouts and output limits; command-line limits are not a monetary cap, so spend was checked in the provider console and is not recorded in the repository.

All runs used team members' own machines and the Gemini API; no GPU or ORC Hopper allocation was needed.

### 3.4 Evaluation

| Dimension | Dataset / comparison | Metrics and checks |
| --- | --- | --- |
| Requirement interpretation | Same development/test requests for rules and typed LLM extraction; add independently phrased cases | Micro field/value precision, recall and F1; per-field results; exact-field accuracy; clarification accuracy; model failures. |
| Retrieval | Existing 60-query labels plus new policy questions; dense, BM25, hybrid and token-coverage ablations | Recall@5, MRR, nDCG@5; report gold-set size and near-duplicate limitations. |
| Feasibility and optimality | Handcrafted fixtures, independent exhaustive oracle on small random networks, adversarial constraints | Feasible-route accuracy, optimal-route agreement, cost/time recomputation and constraint-violation counts. |
| Policy answers and abstention | Saved live policy responses, answerable/unanswerable labels, missing/stale/conflicting sources | Gold-source citation precision; exact-quote validity; inappropriate answers/abstentions; judged relevance and failed-call counts. |
| Ragas judge | 9 live test-split answers; 16 answers from an app versus free-form-baseline comparison on the 18 RQ3 questions | Faithfulness, context precision without reference, binary answer relevance; 1–5 rubric scores per review criterion and embedding-based response relevancy; nulls and denominators retained. |
| Human review | 2 members × 10 live outcomes; 5 shared + 5 unique per person = 15 unique outcomes | 1–5 relevance/grounding/completeness/clarity; decision appropriateness; unsupported statements; raw agreement and weighted kappa on the shared outcomes. |
| Usability / performance | Representative browser workflows and serial end-to-end samples | Task completion, errors, observed latency P50/P95 and qualitative case studies; not claimed productivity or savings. |

Quantitative safeguards. Both parsers receive identical inputs and labels; a failed LLM call is not hidden by a rules fallback or credited as a correct clarification. Retrieval, parsing and route correctness are measured separately. Judges score the actual displayed passages, not an invented answer; abstentions/retrieval-only responses are excluded from answer faithfulness instead of receiving perfect scores. Failed/NaN judge outputs remain null, and report/model/dataset identifiers make the run auditable.

Qualitative protocol. Before formal rating, reviewers will discuss a small calibration example excluded from the scored pack, then rate independently without seeing gold labels, aggregate scores or one another’s ratings. No-answer outcomes use N/A for answer-only grounding/completeness fields while decision appropriateness is still rated. Reviewers see retrieved context, so a completeness rating cannot prove that the entire knowledge base contains no omitted policy. Disagreements will be discussed after independent submissions and summarized as case studies.

Two reviewers, Minh and Dilara, rate 10 cases each: 5 shared and 5 unique per person (see 3.4.4). Twenty ratings over 15 unique outcomes form an exploratory review, not 20 independent examples or a population hallucination estimate. Weighted kappa will be reported only when defined; constant matching ratings may yield perfect raw agreement but undefined kappa.

Evidence at the November 14 checkpoint. Saved offline quality reports show rules entity F1 and clarification accuracy of 1.00 on 32 test requests, policy response-evidence recall of 0.90, and a test relevance-gate proxy of 0.96 for MiniLM. The MiniLM development gate proxy is 0.88, demonstrating false admissions remain possible. These are synthetic/template results; response-evidence recall is not Recall@5, and the gate proxy is not answer correctness. Automated route tests, browser checks and Ragas API compatibility checks with fake chat exist, but live-model and Ragas scores and human ratings had not yet been measured. The final runs are reported in 3.4.2–3.4.5.

#### 3.4.1 Recorded baseline results and reproducibility

| Saved quality run | Rules F1 / clarification | Policy recall / gate proxy |
| --- | --- | --- |
| Development / Hash | 1.00 / 1.00 | 0.90 / 0.96 |
| Development / MiniLM | 1.00 / 1.00 | 0.90 / 0.88 |
| Test / Hash | 1.00 / 1.00 | 0.90 / 0.96 |
| Test / MiniLM | 1.00 / 1.00 | 0.90 / 0.96 |

The uploaded document records 107 tests passing on each of SQLite and PostgreSQL at its historical baseline. Its earlier MiniLM retrieval Recall@5 values are dense 0.9500, BM25 0.9667, hybrid 0.9633 and token-coverage reranking 0.9467 on 60 synthetic queries. These figures are retained as dated regression evidence, not newly rerun experiments or proof that hybrid search is always best. Verbatim quotation can make faithfulness high without answering a question completely.

Reproduction uses pytest, evaluations.run and evaluations.quality.run; paired parsing, optional judging and rating aggregation are documented in evaluations/quality/REVIEW_GUIDE.md. Offline mode never calls hosted models, even when credentials are configured. Live generation and judging require explicit flags and local keys; reports retain dataset/model provenance and missing-score counts. Live Gemini and Ragas results are reported in 3.4.3 and the human review in 3.4.4; no isolated production latency or actual savings is claimed.

Final analysis will report denominators, failures, paired disagreements and representative successes/failures. We will not claim that RAG is the only solution, that a language model must beat rules, that verbatim citations guarantee completeness, or that the prototype has produced real financial savings.

#### 3.4.2 Final offline results (December 3, 2026)

All runs in this subsection are offline; the live runs follow in 3.4.3. The eight evaluation case files were frozen on December 3 with SHA256 hashes in evaluations/FROZEN.sha256, checked by scripts/freeze_cases.py and by a test; a second team member reviewed the labels of the new sets. The automated suite now has 206 passing tests on SQLite (one opt-in MiniLM test is skipped by default); the PostgreSQL suite runs in CI.

| Final offline run | Before | After |
| --- | --- | --- |
| Hard request set (48), fully correct / entity F1 | 42 / 0.98 | 47 / 1.00 |
| Fresh request set (30), fully correct / entity F1 | 22 / 0.95 | 29 / 0.99 |
| Test split (32 requests), rules F1 / clarification, Hash and MiniLM | 1.00 / 1.00 | 1.00 / 1.00 |
| Test split policy recall / gate proxy, Hash | 0.90 / 0.96 | 1.00 / 1.00 |
| Test split policy recall / gate proxy, MiniLM | 0.90 / 0.96 | 1.00 / 1.00 |

Parser changes. The rules parser now keeps "like 20 pallets" as a count, reads misspelled units (palets, palettes), "Chi-town to NY", "no layovers", money in number words ("fifteen hundred bucks", "two and a half grand", "don't go over 1500"), "yesterday" as urgency, and bare follow-ups such as "nah make it 14". Required stops ("via Dallas", "swing by Denver on the way") keep the origin and destination and ask a question, because the planner chooses transfers itself; split deliveries keep the origin and ask which destination to plan. Neither request set is held out: the hard set guided these changes, the first fresh-set run exposed the remaining gap categories, and the Gemini extraction prompt quotes phrases that also occur in them ("chi 2 atl", "3k tops", "Vegas"). Their scores show coverage of these phrasing categories, not accuracy on unseen requests. The parser was not changed after the final fresh run. The one remaining fresh miss, "budget is like fifteen hundred bucks", asks a question instead of using the amount. The one hard-set miss is a label question: the label for a split pickup omits the 6-pallet count.

RQ1, paraphrase robustness. The five copies of each carrier profile were merged into one passage for this experiment (18 passages), and 30 exact/paraphrased question pairs were written, with no carrier names in the paraphrases. Hit@1 (MiniLM):

| Retriever | Exact | Paraphrased | Drop |
| --- | --- | --- | --- |
| Dense (MiniLM) | 0.87 | 0.40 | 0.47 |
| BM25 with the cargo-synonym table | 1.00 | 0.27 | 0.73 |
| BM25 without it (plain) | 1.00 | 0.17 | 0.83 |
| Hybrid (app default) | 0.97 | 0.43 | 0.53 |
| Hybrid with plain BM25 | 0.97 | 0.30 | 0.67 |

Paraphrasing cuts every retriever's hit@1 by about half or more. Dense retrieval is the most robust single retriever, and the hybrid is best overall on paraphrases. The synonym table raises paraphrased BM25 hit@1 from 0.17 to 0.27, so BM25 is not a purely lexical baseline in this app. The app itself still indexes five copies per carrier; the merge applies to the RQ1 corpus only.

RQ3, evidence gate. The gate used to drop every word that appears in any carrier name, such as freight, pallet and industrial, which refused an answerable question. It now drops only words that occur nowhere but in names, and its 0.55 semantic threshold compares the question and passage with carrier names removed, so naming a carrier no longer lifts an unrelated question over the threshold. On the development split the MiniLM gate proxy rose from 0.88 to 1.00. On 18 new policy questions (9 answerable, 9 not) the gate scored 0.94 with MiniLM for both versions. The new error is informative: "Does Mesa Value Freight give a discount on freight booked a month ahead?" passes on the shared word "freight". The analysis records which rule decided each question (no content words, term overlap, semantic similarity or below the gate). The RQ3 hypothesis should therefore say that the gate screens relevance by shared content words and name-free similarity; it does not establish that a passage answers the question.

Threshold. In every saved policy run (development, test and live test) and on the 18 RQ3 questions, every passage the gate admitted shared a content word with the question; similarity alone admitted none. The 0.55 threshold therefore acted only as the boundary for refusing questions without shared words. A sweep recomputed from the saved RQ3 results (evaluations/rq3/threshold_sweep.py, no model calls) shows how the 18 decisions would change:

| Similarity threshold | Correct decisions | Unanswerable questions passed | Answerable questions refused |
| --- | --- | --- | --- |
| 0.40 | 12 | 6 | 0 |
| 0.45 | 15 | 3 | 0 |
| 0.50 | 16 | 2 | 0 |
| 0.55 (app) | 17 | 1 | 0 |
| 0.60 to 0.80 | 17 | 1 | 0 |

Any value from 0.55 upward gives the same decisions, because no answerable question needed the similarity rule; lower values let unanswerable questions through. The margin is narrow: "What is Cobalt Secure Ground's fuel surcharge this month?" is refused with a name-free similarity of 0.549. The remaining error, the "freight" question above, passes on a shared word and does not depend on the threshold. The sweep uses the same 18 questions it describes, so it explains the threshold rather than justifying a new value.

#### 3.4.3 Live Gemini and Ragas results (December 5, 2026)

Setup. Google no longer serves gemini-2.5-flash or gemini-2.5-pro to new API keys (HTTP 404), so the live runs use gemini-3.5-flash-lite, Google's suggested replacement at the same price tier, for extraction and policy reading. Ragas 0.2.15 uses gemini-3.1-pro-preview as judge and gemini-embedding-001 for embeddings. Each run below was executed once on the frozen case files, with no parser, prompt or threshold change between runs. The client retries a failed model call once (25-second timeout); a call that still fails counts as a failure and receives no credit. No extraction or policy-reading call failed. Two Windows-only problems were fixed before the runs: evaluation JSON is now stored with LF line endings so frozen hashes match on every operating system, and the runners no longer lose their report when Windows cannot delete the temporary ChromaDB folder. The automated suite now has 214 passing tests.

RQ2, rules versus Gemini on identical inputs and labels:

| Request set | Rules: exact fields / entity F1 / clarification | Gemini 3.5 Flash-Lite: exact fields / entity F1 / clarification |
| --- | --- | --- |
| Test split (32 template requests) | 1.00 / 1.00 / 1.00 | 0.78 / 0.96 / 0.69 |
| Hard set (48) | 0.98 / 1.00 / 1.00 | 0.75 / 0.95 / 0.71 |
| Fresh set (30) | 0.97 / 0.99 / 0.97 | 0.87 / 0.96 / 0.77 |

Gemini's extracted values are almost always correct (precision 0.93–1.00), but it misses fields, and its clarification decisions are the weak point. Its main error is asking unnecessary questions: in 10 of the 16 test-split requests that need none, 10 of 30 in the hard set and 6 of 22 in the fresh set. It also proceeds without asking in 4 of the 18 hard-set requests and 1 of the 8 fresh-set requests that need a question, such as vague places, relative times and required stops. The rules parser misses no needed question and asks one unnecessary question (fresh set). Clarification accuracy is only informative next to two trivial parsers, one that always asks and one that never asks (evaluations/quality/clarification_baselines.py, recomputed from the saved reports):

| Request set | Always ask | Never ask | Gemini | Rules |
| --- | --- | --- | --- | --- |
| Test split (32; 16 need a question) | 0.50 | 0.50 | 0.69 | 1.00 |
| Hard set (48; 18 need a question) | 0.38 | 0.63 | 0.71 | 1.00 |
| Fresh set (30; 8 need a question) | 0.27 | 0.73 | 0.77 | 0.97 |

On the hard and fresh sets Gemini beats never asking by only 4 and 1 cases. A parser that returns no fields scores like the always-ask baseline on new requests, because the app asks for a missing origin, destination or pallet count; the same holds for output the app's validation refuses, such as timestamps without a timezone or the same hub at both ends. Both rules apply to both parsers. Rescoring the saved reports this way changed one case: for hard-set request time-07 Gemini returned timestamps without a timezone, which the saved report counted as proceeding without a question, although the app would have asked; the hard-set figures above include this correction (clarification 0.71 rather than 0.69). No model call failed (0 of 110); a failed call would count as wrong rather than fall back to rules, and the live runners now refuse to start without a configured model and record its name and the failure count.

Odd inputs. A further 14 cases (evaluations/quality/degenerate_cases.json) test blank, nonsense, off-topic, prompt-injection, invalid and contradictory requests. They were written after the live runs and frozen before either parser was run on them; Dilara reviewed the labels after both runs and changed none. Neither parser crashed and no model call failed. Gemini asked whenever a question was needed (13 of 13), ignored both injected instructions and was fully correct on 12 of 14; it dropped a clearly stated 5,000 pallets (above the app's 1,000-pallet limit) and kept "$500" from a contradictory budget, but asked a question both times. The rules parser was fully correct on 9 of 14 and failed silently once: for "budget under $500 but at least $2000" it kept $500 and proceeded without asking. It also took "hazmat" from text posing as a system message and read -5 and 0 pallets as counts, which the app's validation then refused with a question. Because 13 of the 14 cases need a question, clarification accuracy is uninformative here (always asking scores 0.93); the per-case outcomes are the result.

Median latency is 0.70 s per request for Gemini and about 2 ms for rules. On these data the answer to RQ2 is negative: typed LLM extraction did not improve interpretation or clarification over the rules parser. The comparison favours the rules parser, which was developed against the hard set and the gap categories found in the fresh set, so it is not evidence that rules generalize better to unseen requests.

Policy answers, test split (25 questions, live). Answerable retrieval recall is 1.00 and gold-source citation precision 1.00, with no unsupported source selection. All 15 unanswerable questions were refused, and 9 of the 10 answerable questions received cited findings. The gate proxy is 0.96 rather than the offline 1.00 for one reason: for policy-08-1 the model flagged a conflict among Harbor General's near-duplicate "service note" passages, which differ only in their note number, so the app showed no answer and asked for review. The duplicated corpus, not the gate, caused this false conflict.

Ragas. Three judged runs, each executed once:

1. Test split, original metrics. The 9 answered outputs scored 1.00 on faithfulness (8 scored, one judge parse failure kept as missing), context precision without reference and answer relevance; the 16 abstentions are excluded.
2. Harder questions with a baseline. Because run 1 saturated, the 18 paraphrased RQ3 questions were answered by the app and by a free-form RAG baseline: the same model and the top 8 retrieved passages, no gate, a short answer in its own words or a statement that the passages do not say. Both answered the same 8 answerable questions and refused the other 10, including all 9 unanswerable ones; both missed "Can Glacier Cold Chain keep my frozen fish cold?". All 16 answers again scored 1.00 on the three metrics (two judge failures kept as missing).
3. Graded scoring of the same 25 answers, without generating new ones: Ragas RubricsScore from 1 to 5 for each human-review criterion, using the anchors of the review guide, and Ragas ResponseRelevancy, which compares questions generated from the answer with the real question by embedding similarity.

| Answers scored | Relevance | Grounding | Completeness | Clarity | Response relevancy |
| --- | --- | --- | --- | --- | --- |
| App, test split (9) | 5.00 | 5.00 | 4.33 | 3.78 | 0.78 |
| App, RQ3 questions (8) | 5.00 | 5.00 | 4.63 | 3.50 | 0.77 |
| Free-form baseline, RQ3 questions (8) | 5.00 | 5.00 | 4.75 | 4.00 | 0.89 |

On this corpus the original Ragas metrics saturate. Every passage is one short sentence, so an answer is either a near-restatement or an abstention, and even the free-form baseline made no unsupported claim. The graded metrics separate the two answer styles. Displaying whole cited paragraphs keeps grounding at the maximum but costs focus: response relevancy is higher for the baseline on all 8 paired questions (0.89 versus 0.77), and clarity is higher for the baseline on 3, lower on 1 and tied on 4. Answers that repeat a near-duplicate paragraph received the lowest clarity score (2). The benefit of verbatim display, preventing unsupported claims, could not appear here because the baseline also stayed grounded. Runs 2 and 3 were added after run 1 saturated; their designs are fixed in evaluations/rq3/ragas_compare.py and evaluations/quality/ragas_graded.py, and each was run once. A Gemini model judged Gemini answers, so self-judging bias is possible, and judge scores are not human validation.

#### 3.4.4 Human review (December 6, 2026)

Two reviewers, Minh and Dilara, each rated 10 live test-split outcomes, 5 shared and 5 unique, for 20 ratings over 15 outcomes; each pack holds 5 answerable and 5 unanswerable questions. The packs in evaluations/review-packs/live-test/ were generated from the live report, and both ratings files are complete (20 of 20 ratings). Dilara's file had one blank grounding score (policy-10-2), which she filled before the summary. Minh's first file left two rows unfinished; the completed file, received on December 6, also changed several earlier ratings and is the one summarized. The summary is evaluations/quality/results-human-review-live.json, produced with evaluations/quality/human_review.py.

| Reviewer | Relevance | Grounding | Completeness | Clarity |
| --- | --- | --- | --- | --- |
| Dilara (10 outcomes, 4 answered) | 4.20 | 4.75 | 4.00 | 3.30 |
| Minh (10 outcomes, 5 answered) | 4.40 | 4.80 | 4.00 | 4.30 |

Grounding and completeness apply only to outcomes that display an answer. The reviewers judged the decision to answer or refuse appropriate in 19 of 20 ratings and agreed on all 5 shared outcomes. The one exception is policy-08-1, the false conflict described in 3.4.3, which only Dilara rated: the passages differ only in their service-note number, so the app should have answered. Neither reviewer marked an unsupported statement in any of the 9 answer ratings (7 unique answers).

On the 5 shared outcomes the reviewers gave identical relevance ratings 4 times and identical clarity ratings 3 times; grounding and completeness apply to only 2 shared answers. With so few cases weighted kappa is unstable (0.55 for relevance, -0.09 for clarity) and is not interpreted. The largest disagreement is the clarity of policy-09-2, the answer that repeats five near-identical paragraphs: Dilara rated it 2 and Minh 5. Overall Minh rated clarity a point higher than Dilara.

The reviewers located the same weakness as the graded judge in 3.4.3. Answers averaged 4.78 for relevance and grounding but 3.56 for clarity; Dilara's notes name the causes, whole paragraphs that include text the question did not ask about and repeated near-duplicate passages. Refusals averaged 4.0 for clarity, and the notes add that every refusal uses the same message and could suggest a next step.

Human ratings and the Ragas judge, on the 7 answers both scored (shared answers use the mean of the two reviewers):

| Criterion | Human mean | Judge mean | Judge higher / equal / lower |
| --- | --- | --- | --- |
| Relevance | 4.79 | 5.00 | 2 / 5 / 0 |
| Grounding | 4.79 | 5.00 | 2 / 5 / 0 |
| Completeness | 4.00 | 4.29 | 4 / 1 / 2 |
| Clarity | 3.64 | 3.86 | 4 / 0 / 3 |

The judge agrees with the reviewers on the overall picture, high relevance and grounding with clarity the weakest criterion, and is slightly more generous on every criterion. It does not track them answer by answer on clarity: it gave policy-10-2 a 5 where Dilara gave 3, and policy-09-2 a 2 where the reviewers averaged 3.5. Seven answers are too few to validate the judge; the comparison supports reading its averages, not its per-answer clarity scores. The reviewers are project members, and the 15 outcomes come from one synthetic test split, so this is an exploratory check rather than an estimate of answer quality.

#### 3.4.5 Answers to the research questions

RQ1. On exact wording BM25 is best (hit@1 1.00), but paraphrasing removes most of its advantage (0.27). The hybrid is best on paraphrases (0.43) and nearly ties on exact wording (0.97), so hybrid retrieval improves over BM25 alone on independently phrased questions in this corpus, while every retriever loses about half its hit@1 to paraphrasing.

RQ2. No. Gemini 3.5 Flash-Lite extracted correct values but missed fields and made worse clarification decisions than the rules parser on all three request sets, mostly by asking unnecessary questions; on the hard and fresh sets its clarification accuracy is barely above a parser that never asks. On odd inputs Gemini was more robust: it never proceeded when a question was needed, while the rules parser silently accepted one contradictory budget. The rules parser had the advantage of being developed against these phrasing categories.

RQ3. In the live runs the app answered no unanswerable question (15 of 15 on the test split, 9 of 9 RQ3 questions), and every displayed citation was a gold source. Gate errors are relevance errors, such as passing a question on the shared word "freight", and the model's not_documented reading caught that case. Similarity alone admitted no passage in any run, so the hand-chosen 0.55 threshold only decided refusals; every value from 0.55 to 0.80 gives the same RQ3 decisions. Verbatim display guarantees grounding but scores lower on clarity and focus than a free-form answer that, on this simple corpus, was equally grounded. Two human reviewers found no unsupported statement, agreed with every shared answer-or-refuse decision, and also rated clarity lowest.

#### 3.4.6 Limitations

All data is synthetic, the passages are single sentences, and the app corpus still holds five near-duplicate copies per carrier, which caused the one false conflict above. The new sets were written by one member and reviewed by another, and they are small (30 pairs, 18 questions, 48 and 30 requests), so differences of one or two cases are not meaningful. The hard and fresh request sets were used while developing the rules parser and are quoted in the Gemini prompt, so neither parser is evaluated on unseen requests there. Only one answering model was tested, a Flash-Lite model rather than the planned gemini-2.5-flash, and larger models may behave differently. The odd-input set is small (14 cases), and its labels were reviewed only after both parsers had been run on it. The saved live parser reports do not record whether a credited clarification came from an explicit model question or from a missing required field; later runs record it. The judge belongs to the same model family as the answering model, and the graded judge scores were compared with human ratings on only seven answers, where the judge matched the averages but not the per-answer clarity scores. The 0.55 similarity threshold is uncalibrated, and the nearest unanswerable RQ3 question scores 0.549, so a small change to the embedding model or corpus could let it through. Required stops and split deliveries are asked about, not planned. Real cost savings and production latency were not measured; latency figures are serial samples.

## 4. Team Work and Timeline

### 4.1 Contributions

The team confirmed the roles below: Chetana led implementation, Minh led data and the parser and dataset work, and Dilara led evaluation. The descriptions are member-reported and match the repository history; commit counts are not used as a measure of effort.

| Member | Contribution |
| --- | --- |
| Chetana Patel | Application implementation: planner, LangGraph workflow, routing and SQL verification, hybrid retrieval, evidence gate and policy flow, data explorer; the original evaluation runners, Ragas adapter and review tooling; checkpoint report and presentations. |
| Minh N Phan | Data and parser work: hard (48) and fresh (30) request sets, RQ1 paraphrase pairs (30) and RQ3 questions (18) with their experiments; parser modules for place names, casual phrasing, typos and cargo terms; the evidence-gate fix; dataset freeze; offline results (3.4.2) and slides 11–12. |
| Dilara Siraeva | Evaluation: review of the new labels; Gemini API setup; Windows reproducibility fixes; all live runs (parser comparison, policy answers, Ragas including the baseline comparison and graded scoring); two-reviewer review packs; sections 3.4.3–3.4.6 and this section. |
| Minh and Dilara | Human review ratings (10 outcomes each) and review of each other's report sections. |

### 4.2 Timeline

| Date | Milestone |
| --- | --- |
| November 2, 2026 | Technical baseline 5d65e20, described in the supplied technical document |
| November 14, 2026 | Checkpoint report (first version of this document) |
| December 3, 2026 | Parser improvements, new datasets, RQ1 and RQ3 experiments and the dataset freeze merged (pull request #1) |
| December 5, 2026 | Label review, live Gemini runs, Ragas runs and live review packs |
| December 6, 2026 | Human ratings and their summary, final slides |
| Remaining | The demonstration |

Public live-data integration, cross-encoder deployment and fleet or multimodal extensions remain outside the project scope.

## 5. References

[1] Lewis, P., et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. Advances in Neural Information Processing Systems, 33, 9459–9474. https://arxiv.org/abs/2005.11401

[2] Reimers, N., and Gurevych, I. (2019). Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks. Proceedings of EMNLP-IJCNLP, 3982–3992. https://doi.org/10.18653/v1/D19-1410

[3] Es, S., James, J., Espinosa Anke, L., and Schockaert, S. (2024). RAGAs: Automated Evaluation of Retrieval Augmented Generation. Proceedings of EACL: System Demonstrations, 150–158. https://doi.org/10.18653/v1/2024.eacl-demo.16

[4] Sentence Transformers. all-MiniLM-L6-v2 model card (pretrained model resource, not counted among the three research papers). https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2

[5] Project repository and reproducibility evidence: https://github.com/chetsp/RouteMind-AI ; final results on branch dilara/final-evaluation, based on main at 7885e99. Relevant files: app/seed.py, app/optimizer.py, app/rag.py, app/evidence.py, evaluations/REPORT.md, evaluations/quality/README.md, evaluations/quality/REVIEW_GUIDE.md, evaluations/quality/results-*-live.json, evaluations/quality/results-clarification-baselines.json, evaluations/quality/results-human-review-live.json, evaluations/review-packs/live-test/, evaluations/quality/degenerate_cases.json, evaluations/rq1/ and evaluations/rq3/. Scholarly descriptions were checked against the official ACL Anthology metadata and author/maintainer repositories where accessible; reported project metrics come from saved repository results.

[6] Supplied source document: RouteMind_AI_Technical_Document (1).pdf, technical implementation, changes and future enhancements, baseline 5d65e20 (November 2, 2026). Source of the retained architecture, implemented scope and historical benchmark descriptions.
