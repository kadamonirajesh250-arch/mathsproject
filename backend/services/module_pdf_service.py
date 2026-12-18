"""Generate and manage the 10 Module AI Course PDF note files."""

import textwrap
from pathlib import Path
from typing import Dict, List, Tuple

from ..database import SAMPLES_DIR

MODULES_PDF_DIR = SAMPLES_DIR / "modules"


def _pdf_escape(text: str) -> str:
    """Escape ASCII text for PDF literal strings."""
    ascii_text = (
        text.replace("–", "-")
        .replace("—", "-")
        .replace("’", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("•", "-")
        .replace("→", "->")
        .replace("≤", "<=")
        .replace("≥", ">=")
    )
    ascii_text = ascii_text.encode("latin-1", "replace").decode("latin-1")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_text_pdf_bytes(title: str, sections: List[Tuple[str, List[str]]]) -> bytes:
    """Build a valid multi-page text-based PDF 1.4 document extractable by pypdf."""
    # Flatten sections into styled lines: (is_heading, text)
    styled_lines: List[Tuple[bool, str]] = [(True, title), (False, "")]
    for heading, paragraphs in sections:
        styled_lines.append((True, heading))
        for para in paragraphs:
            wrapped = textwrap.wrap(para, width=84) or [""]
            for w in wrapped:
                styled_lines.append((False, w))
            styled_lines.append((False, ""))

    # Paginate lines (Letter: 612 x 792 pt)
    pages_lines: List[List[Tuple[bool, str]]] = []
    current_page: List[Tuple[bool, str]] = []
    y = 740
    for is_heading, line in styled_lines:
        step = 18 if is_heading else 14
        if y - step < 55:
            pages_lines.append(current_page)
            current_page = []
            y = 740
        current_page.append((is_heading, line))
        y -= step
    if current_page:
        pages_lines.append(current_page)

    # Object layout:
    # 1: Catalog
    # 2: Pages
    # 3: Font regular (/F1 Helvetica)
    # 4: Font bold (/F2 Helvetica-Bold)
    # 5..(4 + 2*N): pairs of (Page obj, Content stream obj)
    num_pages = len(pages_lines)
    objects: Dict[int, bytes] = {}
    page_ids: List[int] = []

    next_id = 5
    for page_items in pages_lines:
        page_obj_id = next_id
        content_obj_id = next_id + 1
        next_id += 2
        page_ids.append(page_obj_id)

        stream_cmds = ["BT"]
        cur_y = 740
        for is_heading, line in page_items:
            if line:
                font = "/F2" if is_heading else "/F1"
                size = 13 if is_heading else 10.5
                stream_cmds.append(f"{font} {size} Tf")
                stream_cmds.append(f"1 0 0 1 54 {cur_y} Tm ({_pdf_escape(line)}) Tj")
            cur_y -= 18 if is_heading else 14
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        objects[content_obj_id] = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream"
        )
        objects[page_obj_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_obj_id} 0 R >>"
        ).encode("latin-1")

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[2] = f"<< /Type /Pages /Kids [{kids_str}] /Count {num_pages} >>".encode("latin-1")
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    objects[4] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"

    # Assemble PDF with accurate byte offsets
    buf = bytearray(b"%PDF-1.4\n")
    offsets: Dict[int, int] = {}
    total_objs = 4 + 2 * num_pages
    for obj_id in range(1, total_objs + 1):
        offsets[obj_id] = len(buf)
        buf.extend(f"{obj_id} 0 obj\n".encode("latin-1"))
        buf.extend(objects[obj_id])
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {total_objs + 1}\n".encode("latin-1"))
    buf.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, total_objs + 1):
        buf.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("latin-1"))

    buf.extend(
        f"trailer\n<< /Size {total_objs + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(buf)


MODULE_PDF_SPECS: List[Dict] = [
    {
        "filename": "module_01_intro_to_ai.pdf",
        "module_name": "Module I – Introduction to Artificial Intelligence",
        "title": "Module I PDF Notes – Introduction to Artificial Intelligence",
        "sections": [
            (
                "Module I: Introduction to Artificial Intelligence",
                [
                    "1. Definition of AI: Artificial Intelligence is the study and design of systems that perceive their environment and take actions to maximize their chance of achieving goals. AI spans thinking humanly, acting humanly (Turing Test), thinking rationally (logic), and acting rationally (rational agents).",
                    "2. AI Applications in Industries: Healthcare (diagnostic imaging, drug discovery), Finance (fraud detection, algorithmic trading), Transportation (autonomous vehicles, route optimization), Education (personalized tutoring), and Manufacturing (predictive maintenance).",
                    "3. Intelligent Agents and Their Types: An agent perceives via sensors and acts via actuators using an agent function mapping percept sequences to actions. PEAS stands for Performance measure, Environment, Actuators, Sensors.",
                    "Agent Types: Simple Reflex Agents (condition-action rules), Model-Based Reflex Agents (internal state), Goal-Based Agents (search and planning), Utility-Based Agents (utility function maximizing happiness), and Learning Agents (critic, learning element, performance element, problem generator).",
                    "4. AI Ethics, Subfields, and Advancements: Subfields include Search, Knowledge Representation, Planning, Machine Learning, NLP, Computer Vision, and Robotics. Key ethical concerns include algorithmic bias, privacy, transparency/explainability, accountability, and safe deployment.",
                ],
            ),
        ],
    },
    {
        "filename": "module_02_uninformed_search.pdf",
        "module_name": "Module II – Uninformed Search Strategies",
        "title": "Module II PDF Notes – Uninformed Search Strategies",
        "sections": [
            (
                "Module II: Uninformed (Blind) Search Strategies",
                [
                    "1. State Space Search: A problem is defined by an initial state, actions, transition model, goal test, and path cost. Uninformed search strategies have no additional information about states beyond the problem definition.",
                    "2. Breadth-First Search (BFS): Uses a FIFO queue to expand the shallowest unexpanded node first. Complete if branching factor b is finite; optimal when all step costs are equal. Time and space complexity: O(b^d).",
                    "3. Depth-First Search (DFS): Uses a LIFO stack to expand the deepest node first. Space complexity is linear O(bm) where m is maximum depth, but DFS is neither complete in infinite spaces nor optimal.",
                    "4. Uniform Cost Search (UCS): Expands the node with the lowest cumulative path cost g(n) using a min-priority queue. Performs the goal test when a node is popped for expansion. Complete and optimal for positive step costs.",
                    "5. Depth-Limited Search (DLS) & Iterative Deepening DFS (IDDFS): DLS imposes a depth limit l to avoid infinite paths. IDDFS runs DLS with increasing limits l = 0, 1, 2, ... combining BFS completeness and optimality (for unit costs) with DFS linear memory O(bd).",
                ],
            ),
        ],
    },
    {
        "filename": "module_03_informed_search.pdf",
        "module_name": "Module III – Informed Search Strategies",
        "title": "Module III PDF Notes – Informed Search Strategies",
        "sections": [
            (
                "Module III: Informed (Heuristic) Search Strategies",
                [
                    "1. Best-First Search & Greedy Best-First Search: Uses an evaluation function f(n) incorporating a heuristic estimate h(n) of the cheapest path from node n to a goal. Greedy Best-First uses f(n) = h(n), which is fast but neither complete nor optimal.",
                    "2. A* Search: Evaluates nodes using f(n) = g(n) + h(n), where g(n) is the exact path cost from the start state to n and h(n) is the estimated cost from n to the goal.",
                    "Admissible Heuristic: 0 <= h(n) <= h*(n) for all n (never overestimates true goal cost). Guarantees optimality for A* tree search. Consistent (Monotone) Heuristic: h(n) <= c(n, a, n') + h(n'), guaranteeing optimality for A* graph search.",
                    "3. Hill-Climbing Search: A local search algorithm that moves continuously toward increasing value (or decreasing cost) without maintaining a search tree. Can get stuck in local maxima, ridges, or plateaus. Variants include stochastic, first-choice, and random-restart hill climbing.",
                    "4. Beam Search: Keeps only the k best states (beam width k) at each depth level to bound memory usage, trading completeness and optimality for speed and low memory.",
                ],
            ),
        ],
    },
    {
        "filename": "module_04_game_playing.pdf",
        "module_name": "Module IV – Optimal Decisions in Games",
        "title": "Module IV PDF Notes – Optimal Decisions in Games",
        "sections": [
            (
                "Module IV: Adversarial Search & Optimal Decisions in Games",
                [
                    "1. Perfect Decisions (Minimax Algorithm): Models deterministic, zero-sum, turn-taking games between MAX (maximizing utility) and MIN (minimizing utility). Minimax backs up terminal utility values recursively from leaves to root. Time: O(b^m), Space: O(bm).",
                    "2. Imperfect Real-Time Decisions: When full game trees are too deep, search cuts off at a depth limit and replaces utility with a heuristic evaluation function Eval(s), enhanced by quiescence search to avoid horizon effects.",
                    "3. Alpha-Beta Pruning: Computes the exact same optimal Minimax move while pruning branches that cannot affect the final decision. Alpha is the best already explored option along the path for MAX; Beta is the best option for MIN. Prune whenever alpha >= beta. With ideal move ordering, time drops to O(b^(m/2)).",
                    "4. Stochastic Games & Expectiminimax: Games with chance (dice, card draws) add CHANCE nodes alongside MAX and MIN. Expectiminimax computes expected utility as the probability-weighted sum of child values.",
                ],
            ),
        ],
    },
    {
        "filename": "module_05_propositional_logic.pdf",
        "module_name": "Module V – Knowledge Representation & Propositional Logic",
        "title": "Module V PDF Notes – Propositional Logic",
        "sections": [
            (
                "Module V: Knowledge-Based Agents & Propositional Logic",
                [
                    "1. Knowledge-Based Agents: Maintain a Knowledge Base (KB) of sentences expressed in a representation language and use an inference engine to TELL new facts and ASK queries.",
                    "2. Wumpus World Problem: A classic 4x4 grid benchmark illustrating partial observability, breeze near pits, stench near the Wumpus, and logical deduction to find gold safely.",
                    "3. Propositional Logic Syntax & Semantics: Atomic propositions (P, Q) combined using negation (~), conjunction (^), disjunction (v), implication (->), and biconditional (<->). Soundness means deriving only entailed sentences; completeness means deriving all entailed sentences.",
                    "4. Inference Rules and Resolution: Key rules include Modus Ponens (from P -> Q and P, infer Q), And-Elimination, and Resolution. Resolution operates on Conjunctive Normal Form (CNF) clauses: from (A v B) and (~B v C), infer (A v C). Proof by refutation checks if KB ^ ~alpha derives the empty clause.",
                ],
            ),
        ],
    },
    {
        "filename": "module_06_first_order_logic.pdf",
        "module_name": "Module VI – First-Order Logic & Inference",
        "title": "Module VI PDF Notes – First-Order Logic & Inference",
        "sections": [
            (
                "Module VI: First-Order Logic (FOL) & Inference",
                [
                    "1. FOL Syntax & Semantics: Represents objects, relations (predicates), and functions. More expressive than propositional logic because it models domains with objects and relationships.",
                    "2. Quantifiers and Predicates: Universal quantifier (forall x) expresses properties true for all objects (typically paired with ->). Existential quantifier (exists x) expresses that at least one object satisfies a property (typically paired with ^).",
                    "3. Unification and Lifting: Unification finds a substitution theta making two logical expressions identical: UNIFY(p, q) = theta. Generalized Modus Ponens lifts propositional inference to FOL using unification.",
                    "4. Forward and Backward Chaining: Forward chaining is data-driven reasoning from known facts to conclusions (used in rule engines). Backward chaining is goal-driven reasoning working backward from a query to supporting facts (used in Prolog).",
                ],
            ),
        ],
    },
    {
        "filename": "module_07_bayesian_networks.pdf",
        "module_name": "Module VII – Uncertain Knowledge & Bayesian Networks",
        "title": "Module VII PDF Notes – Uncertain Knowledge & Bayesian Networks",
        "sections": [
            (
                "Module VII: Probability & Bayesian Networks",
                [
                    "1. Probability Basics & Conditional Probability: Agents in partially observable worlds act under uncertainty using probability P(A) in [0, 1]. Conditional probability is P(A | B) = P(A ^ B) / P(B). Product rule: P(A ^ B) = P(A | B) P(B).",
                    "2. Bayes' Rule and Probabilistic Inference: P(Cause | Effect) = [P(Effect | Cause) * P(Cause)] / P(Effect). Enables diagnostic inference from observed evidence back to hidden causes.",
                    "3. Bayesian Networks: A Directed Acyclic Graph (DAG) where nodes are random variables, directed edges indicate direct causal/conditional influence, and each node stores a Conditional Probability Table (CPT) P(X_i | Parents(X_i)). Full joint distribution: P(X_1..X_n) = prod_i P(X_i | Parents(X_i)).",
                    "4. Exact & Approximate Inference: Exact inference (Enumeration, Variable Elimination) sums out hidden variables. Approximate inference uses sampling methods such as Prior Sampling, Rejection Sampling, Likelihood Weighting, and Gibbs Sampling (MCMC).",
                ],
            ),
        ],
    },
    {
        "filename": "module_08_automated_planning.pdf",
        "module_name": "Module VIII – Automated Planning",
        "title": "Module VIII PDF Notes – Automated Planning",
        "sections": [
            (
                "Module VIII: Automated Planning",
                [
                    "1. Classical Planning & STRIPS: Represents states as conjunctions of positive ground literals and actions with Preconditions, Add lists, and Delete lists (PDDL / STRIPS). Closed-world assumption: unmentioned literals are false.",
                    "2. State-Space & Plan-Space Planning: Progression (forward state-space search) starts from initial state toward goal. Regression (backward search) starts from goal literals. Plan-space (partial-order) planning searches over plans rather than states using open preconditions and causal links.",
                    "3. Planning Graphs (GraphPlan): Alternates state levels S_i and action levels A_i, tracking mutex (mutually exclusive) relationships between actions and literals to derive strong heuristics and extract valid parallel plans.",
                    "4. Hierarchical Task Network (HTN) Planning: Decomposes high-level abstract tasks into smaller subtasks and primitive actions via predefined refinement methods, scaling well to complex real-world workflows.",
                ],
            ),
        ],
    },
    {
        "filename": "module_09_machine_learning.pdf",
        "module_name": "Module IX – Machine Learning Fundamentals",
        "title": "Module IX PDF Notes – Machine Learning Fundamentals",
        "sections": [
            (
                "Module IX: Machine Learning Fundamentals",
                [
                    "1. Learning Paradigms: Supervised Learning (labeled input-output pairs for classification/regression), Unsupervised Learning (discovering clusters/patterns without labels), and Reinforcement Learning (learning a policy via rewards and penalties).",
                    "2. Decision Trees & Information Gain: Splits attributes greedily by maximizing Information Gain = Entropy(S) - sum_v (|S_v|/|S|) Entropy(S_v), where Entropy(S) = -sum_i p_i log2(p_i).",
                    "3. Linear Regression & Classification: Linear regression fits y = w^T x + b by minimizing Mean Squared Error (MSE). Logistic regression uses the sigmoid function for binary classification probabilities.",
                    "4. Model Evaluation & Overfitting: Overfitting occurs when a model memorizes training noise and generalizes poorly. Prevented via train/validation/test splits, k-fold cross-validation, regularization (L1/L2), pruning, and measuring accuracy, precision, recall, and F1-score.",
                ],
            ),
        ],
    },
    {
        "filename": "module_10_nlp_and_systems.pdf",
        "module_name": "Module X – Natural Language Processing & Intelligent Systems",
        "title": "Module X PDF Notes – NLP & Intelligent Systems",
        "sections": [
            (
                "Module X: Natural Language Processing & Intelligent Systems",
                [
                    "1. Language Models & N-grams: Assigns probability to word sequences P(w_1..w_m). N-gram models approximate P(w_i | w_1..w_{i-1}) using the previous n-1 words (unigram, bigram, trigram) with smoothing (Laplace/Kneser-Ney) for unseen words.",
                    "2. Syntactic & Semantic Analysis: Tokenization, Part-of-Speech (POS) tagging, Context-Free Grammars (CFG) for parsing sentence structure, Named Entity Recognition (NER), and word embeddings capturing semantic similarity.",
                    "3. Information Retrieval & Chatbots: IR retrieves relevant documents using TF-IDF weighting, inverted indices, and cosine similarity. Grounded Q&A chatbots combine retrieval with generative synthesis to answer questions accurately.",
                    "4. Robotics & Computer Vision Applications: Computer vision covers image classification, object detection, and segmentation. Robotics integrates perception (LiDAR, cameras), localization (SLAM), motion planning, and actuator control.",
                ],
            ),
        ],
    },
]


def ensure_module_pdfs() -> List[Dict]:
    """Ensure all 10 module PDF files exist on disk and return their metadata."""
    MODULES_PDF_DIR.mkdir(parents=True, exist_ok=True)
    items: List[Dict] = []
    for idx, spec in enumerate(MODULE_PDF_SPECS, start=1):
        pdf_path = MODULES_PDF_DIR / spec["filename"]
        if not pdf_path.exists() or pdf_path.stat().st_size < 200:
            pdf_bytes = build_text_pdf_bytes(spec["title"], spec["sections"])
            pdf_path.write_bytes(pdf_bytes)
        items.append(
            {
                "module_number": idx,
                "filename": spec["filename"],
                "module_name": spec["module_name"],
                "title": spec["title"],
                "file_path": pdf_path,
                "size_kb": round(pdf_path.stat().st_size / 1024.0, 2),
            }
        )
    return items
