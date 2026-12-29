"""Pre-loaded 20 versatile multi-subject uploaded PDF study documents and optional demo analytics."""

import json
import re
from datetime import datetime, timedelta, timezone
from typing import List, Tuple
from sqlalchemy.orm import Session

from .. import models
from ..ai.gemini_client import GeminiService
from ..database import UPLOADS_DIR
from .adaptive_service import compute_revision_status, get_or_create_topic
from .auth_service import ensure_default_subject, hash_password
from .planner_service import generate_study_tasks
from .pdf_service import (
    build_text_pdf_bytes,
    extract_chapters_and_topics,
    extract_text_from_pdf_bytes,
    safe_upload_path,
    sync_document_topics,
)

VERSATILE_SAMPLE_NOTES = [
    {
        "subject": "Computer Science",
        "color": "#0284c7",
        "module_name": "Algorithms & Search",
        "title": "Graph Search & A* Algorithms",
        "content": (
            "# Breadth-First Search (BFS)\n"
            "Breadth-First Search uses a FIFO queue to explore graph vertices level by level from a start node. "
            "BFS guarantees the shortest path in unweighted graphs and runs in O(V + E) time complexity.\n\n"
            "# Depth-First Search (DFS)\n"
            "Depth-First Search uses recursion or a LIFO stack to explore as deep as possible along each branch before backtracking. "
            "DFS requires O(V) auxiliary space on trees and detects cycles in directed and undirected graphs.\n\n"
            "# A* Heuristic Search\n"
            "A* evaluates candidate paths with f(n) = g(n) + h(n), combining exact cost g(n) and estimated heuristic h(n). "
            "When h(n) is admissible and never overestimates true cost, A* is guaranteed to return an optimal shortest path."
        ),
    },
    {
        "subject": "Biology",
        "color": "#16a34a",
        "module_name": "Cell Biology",
        "title": "Photosynthesis & Cellular Respiration",
        "content": (
            "# Photosynthesis Overview\n"
            "Photosynthesis converts solar light energy, carbon dioxide, and water into glucose and oxygen inside chloroplasts. "
            "Chlorophyll pigments absorb red and blue wavelengths while reflecting green light.\n\n"
            "# Light-Dependent Reactions & Calvin Cycle\n"
            "Light-dependent reactions occur in thylakoid membranes to generate ATP, NADPH, and oxygen gas. "
            "The Calvin Cycle takes place in the stroma and fixes carbon dioxide into three-carbon sugars.\n\n"
            "# Cellular Respiration\n"
            "Cellular respiration breaks down glucose in mitochondria via glycolysis, the Krebs cycle, and oxidative phosphorylation to synthesize ATP."
        ),
    },
    {
        "subject": "Physics",
        "color": "#0d9488",
        "module_name": "Thermodynamics",
        "title": "Laws of Thermodynamics & Heat Engines",
        "content": (
            "# First Law of Thermodynamics\n"
            "Energy cannot be created or destroyed, only converted between forms. "
            "Internal energy change equals heat added minus mechanical work done: Delta U = Q - W.\n\n"
            "# Second Law & Entropy\n"
            "Heat flows spontaneously from hotter reservoirs to colder reservoirs, and entropy of an isolated system never decreases. "
            "Entropy measures microscopic disorder and energy dispersal across accessible microstates.\n\n"
            "# Carnot Efficiency\n"
            "The maximum theoretical efficiency of a reversible heat engine between temperatures T_H and T_C is eta = 1 - (T_C / T_H)."
        ),
    },
    {
        "subject": "Mathematics",
        "color": "#4f46e5",
        "module_name": "Linear Algebra",
        "title": "Eigenvalues, Eigenvectors & Matrix Rank",
        "content": (
            "# Eigenvalues and Eigenvectors\n"
            "For a square matrix A, a nonzero vector v is an eigenvector with eigenvalue lambda if A*v = lambda*v. "
            "Eigenvalues are roots of the characteristic polynomial det(A - lambda*I) = 0.\n\n"
            "# Matrix Rank and Nullity\n"
            "Matrix rank equals the number of linearly independent columns or rows, matching the dimension of the column space. "
            "By the Rank-Nullity Theorem, rank(A) + nullity(A) equals the number of columns.\n\n"
            "# Diagonalization\n"
            "A square matrix is diagonalizable when it possesses a full set of linearly independent eigenvectors, allowing fast matrix powers."
        ),
    },
    {
        "subject": "Mathematics",
        "color": "#4f46e5",
        "module_name": "Calculus",
        "title": "Derivatives, Integrals & Fundamental Theorem",
        "content": (
            "# Differentiation Rules\n"
            "The derivative f'(x) measures instantaneous rate of change and tangent slope at a point. "
            "Key rules include the power rule, product rule, quotient rule, and chain rule for composite functions.\n\n"
            "# Definite & Indefinite Integrals\n"
            "Integration accumulates continuous quantities such as area under a curve, work, and probability density. "
            "Substitution and integration by parts simplify products and composite integrands.\n\n"
            "# Fundamental Theorem of Calculus\n"
            "Differentiation and integration are inverse operations: if F'(x) = f(x), then the definite integral from a to b equals F(b) - F(a)."
        ),
    },
    {
        "subject": "Computer Science",
        "color": "#0284c7",
        "module_name": "Data Structures",
        "title": "Trees, Heaps & Hash Tables",
        "content": (
            "# Binary Search Trees (BST)\n"
            "In a Binary Search Tree, left subtree keys are smaller than the root and right subtree keys are larger. "
            "Balanced trees such as AVL and Red-Black trees guarantee O(log n) search, insert, and delete.\n\n"
            "# Binary Heaps & Priority Queues\n"
            "A binary min-heap stores the smallest element at the root and supports O(log n) insertion and extract-min operations.\n\n"
            "# Hash Tables & Collisions\n"
            "Hash tables map keys to array buckets using a hash function for O(1) average lookup, resolving collisions via chaining or open addressing."
        ),
    },
    {
        "subject": "Computer Science",
        "color": "#0284c7",
        "module_name": "Operating Systems",
        "title": "Process Scheduling, Deadlocks & Virtual Memory",
        "content": (
            "# CPU Process Scheduling\n"
            "Operating systems schedule processes using Round Robin, Shortest Job First, and Priority Scheduling to balance throughput and response time.\n\n"
            "# Deadlocks & Coffman Conditions\n"
            "Deadlock requires four simultaneous conditions: mutual exclusion, hold and wait, no preemption, and circular wait. "
            "Banker's Algorithm prevents deadlock by checking whether resource allocation preserves a safe execution sequence.\n\n"
            "# Virtual Memory & Paging\n"
            "Paging divides logical memory into fixed-size pages mapped onto physical frames via page tables and a Translation Lookaside Buffer (TLB)."
        ),
    },
    {
        "subject": "Computer Science",
        "color": "#0284c7",
        "module_name": "Database Management",
        "title": "SQL Normalization, ACID & Indexing",
        "content": (
            "# Relational Normalization (1NF to BCNF)\n"
            "Normalization eliminates update anomalies and redundant data by organizing tables using functional dependencies. "
            "Third Normal Form (3NF) removes transitive dependencies on non-key attributes.\n\n"
            "# ACID Transaction Properties\n"
            "Database transactions guarantee Atomicity, Consistency, Isolation, and Durability across concurrent failures.\n\n"
            "# B+ Tree Indexing\n"
            "B+ trees store sorted keys in balanced multi-way nodes so range queries and equality lookups stay fast on disk."
        ),
    },
    {
        "subject": "Computer Science",
        "color": "#0284c7",
        "module_name": "Computer Networks",
        "title": "OSI Model, TCP/IP & HTTP Protocols",
        "content": (
            "# OSI & TCP/IP Layers\n"
            "Networking stacks separate responsibilities across Physical, Data Link, Network, Transport, and Application layers. "
            "IP handles logical packet routing while MAC addresses govern local frame delivery.\n\n"
            "# TCP vs UDP Transport\n"
            "TCP provides reliable ordered byte streams via three-way handshakes, acknowledgments, and congestion control. "
            "UDP offers low-latency connectionless datagrams suited for live media and DNS queries.\n\n"
            "# HTTP & TLS Encryption\n"
            "HTTPS secures web requests over TLS encryption using asymmetric key exchange and symmetric session ciphers."
        ),
    },
    {
        "subject": "Chemistry",
        "color": "#ea580c",
        "module_name": "Physical Chemistry",
        "title": "Chemical Bonding, Acids & Reaction Kinetics",
        "content": (
            "# Ionic and Covalent Bonding\n"
            "Ionic bonds form by electron transfer between metals and nonmetals, whereas covalent bonds share electron pairs between atoms. "
            "Electronegativity differences determine bond polarity and dipole moments.\n\n"
            "# Acids, Bases & pH Scale\n"
            "Bronsted-Lowry acids donate protons (H+) while bases accept protons; pH equals -log10[H+] in aqueous solutions.\n\n"
            "# Reaction Kinetics & Catalysts\n"
            "Reaction rates depend on reactant concentration, temperature, and activation energy; catalysts lower activation energy without being consumed."
        ),
    },
    {
        "subject": "Chemistry",
        "color": "#ea580c",
        "module_name": "Organic Chemistry",
        "title": "Functional Groups & Hydrocarbon Reactions",
        "content": (
            "# Alkanes, Alkenes & Alkynes\n"
            "Alkanes contain single carbon-carbon sigma bonds, alkenes contain double bonds with pi overlap, and alkynes contain triple bonds.\n\n"
            "# Key Functional Groups\n"
            "Alcohols (-OH), aldehydes (-CHO), ketones (C=O), carboxylic acids (-COOH), and amines (-NH2) dictate organic reactivity and boiling points.\n\n"
            "# Substitution and Addition Reactions\n"
            "Nucleophilic substitution (SN1 and SN2) replaces leaving groups on saturated carbons, while electrophilic addition opens double bonds."
        ),
    },
    {
        "subject": "Biology",
        "color": "#16a34a",
        "module_name": "Genetics",
        "title": "DNA Replication, Transcription & Mendelian Genetics",
        "content": (
            "# DNA Structure & Replication\n"
            "DNA forms a double helix with complementary base pairing (A with T, C with G). "
            "DNA polymerase synthesizes leading and lagging strands semi-conservatively.\n\n"
            "# Transcription & Translation\n"
            "RNA polymerase transcribes DNA genes into mRNA, which ribosomes translate into amino acid polypeptide chains using tRNA anticodons.\n\n"
            "# Mendelian Inheritance\n"
            "Dominant and recessive alleles segregate independently during gamete formation, producing predictable genotype and phenotype ratios."
        ),
    },
    {
        "subject": "Physics",
        "color": "#0d9488",
        "module_name": "Classical Mechanics",
        "title": "Newton Laws, Work-Energy & Momentum",
        "content": (
            "# Newton Laws of Motion\n"
            "Newton's First Law defines inertia; the Second Law states F = m*a; the Third Law pairs equal and opposite action-reaction forces.\n\n"
            "# Work and Kinetic Energy\n"
            "Mechanical work W = F*d*cos(theta) equals the net change in kinetic energy (1/2)m*v^2.\n\n"
            "# Conservation of Linear Momentum\n"
            "In isolated systems with zero external net force, total momentum p = m*v stays conserved across elastic and inelastic collisions."
        ),
    },
    {
        "subject": "Physics",
        "color": "#0d9488",
        "module_name": "Electromagnetism",
        "title": "Coulomb Law, Ohm Law & Faraday Induction",
        "content": (
            "# Electrostatics & Electric Fields\n"
            "Coulomb's Law quantifies electrostatic force proportional to charge product and inversely proportional to distance squared.\n\n"
            "# Electric Circuits & Ohm Law\n"
            "Voltage V equals current I multiplied by resistance R (V = I*R), while Kirchhoff's laws conserve charge and energy around loops.\n\n"
            "# Faraday Electromagnetic Induction\n"
            "A time-varying magnetic flux through a coil induces an electromotive force opposing the flux change according to Lenz's Law."
        ),
    },
    {
        "subject": "Mathematics",
        "color": "#4f46e5",
        "module_name": "Probability & Statistics",
        "title": "Bayes Theorem, Distributions & Hypothesis Testing",
        "content": (
            "# Conditional Probability & Bayes Theorem\n"
            "Bayes Theorem updates prior beliefs using observed likelihoods: P(A|B) = P(B|A)*P(A) / P(B).\n\n"
            "# Normal & Binomial Distributions\n"
            "The Binomial distribution models discrete successes across n independent trials; the Normal curve describes continuous measurements via mean and standard deviation.\n\n"
            "# Hypothesis Testing & p-Values\n"
            "Statistical tests compare sample evidence against a null hypothesis; low p-values indicate results unlikely under random chance alone."
        ),
    },
    {
        "subject": "Economics",
        "color": "#ca8a04",
        "module_name": "Micro & Macroeconomics",
        "title": "Supply-Demand Equilibrium, GDP & Inflation",
        "content": (
            "# Supply, Demand & Market Equilibrium\n"
            "Market equilibrium occurs where quantity demanded equals quantity supplied, establishing clearing price without surplus or shortage.\n\n"
            "# Gross Domestic Product (GDP)\n"
            "GDP measures the total market value of final goods and services produced within an economy via consumption, investment, government spending, and net exports.\n\n"
            "# Inflation & Monetary Policy\n"
            "Central banks adjust interest rates and money supply to balance inflation stability with full employment."
        ),
    },
    {
        "subject": "History",
        "color": "#be123c",
        "module_name": "Modern World History",
        "title": "Industrial Revolution & Global Trade Shifts",
        "content": (
            "# Origins of the Industrial Revolution\n"
            "Beginning in 18th-century Britain, mechanization, steam power, and coal metallurgy transformed agrarian workshops into factory production.\n\n"
            "# Urbanization & Social Reform\n"
            "Rapid migration to industrial cities reshaped labor laws, public sanitation, railways, and universal education movements.\n\n"
            "# Global Economic Integration\n"
            "Steamships, telegraphs, and standardized manufacturing accelerated international trade networks across continents."
        ),
    },
    {
        "subject": "Psychology",
        "color": "#7c3aed",
        "module_name": "Cognitive Psychology",
        "title": "Memory Systems, Conditioning & Cognitive Biases",
        "content": (
            "# Sensory, Working & Long-Term Memory\n"
            "Information flows from brief sensory registers through capacity-limited working memory into durable long-term encoding.\n\n"
            "# Classical and Operant Conditioning\n"
            "Classical conditioning pairs neutral stimuli with natural responses, whereas operant conditioning shapes behavior via reinforcement and punishment.\n\n"
            "# Spaced Repetition & Active Recall\n"
            "Testing memory actively at expanding intervals strengthens synaptic consolidation far better than passive rereading."
        ),
    },
    {
        "subject": "Electronics",
        "color": "#0891b2",
        "module_name": "Digital Logic",
        "title": "Boolean Algebra, Logic Gates & Flip-Flops",
        "content": (
            "# Boolean Algebra & De Morgan Laws\n"
            "Digital circuits manipulate binary 0 and 1 states using AND, OR, NOT, NAND, and XOR gates governed by De Morgan identities.\n\n"
            "# Combinational Circuits\n"
            "Adders, multiplexers, decoders, and encoders compute outputs solely from present input combinations.\n\n"
            "# Sequential Logic & Flip-Flops\n"
            "D and JK flip-flops store 1-bit state synchronized to clock edges, forming registers, counters, and CPU pipelines."
        ),
    },
    {
        "subject": "Environmental Science",
        "color": "#15803d",
        "module_name": "Ecology & Climate",
        "title": "Carbon Cycle, Biodiversity & Renewable Energy",
        "content": (
            "# Global Carbon Cycle\n"
            "Carbon circulates continuously among atmospheric CO2, terrestrial biomass, soil organic matter, and deep ocean reservoirs.\n\n"
            "# Ecosystem Biodiversity & Food Webs\n"
            "Producers, consumers, and decomposers sustain nutrient recycling; higher biodiversity improves ecosystem resilience to disturbance.\n\n"
            "# Renewable Energy Transitions\n"
            "Solar photovoltaics, wind turbines, hydroelectric storage, and grid modernization reduce greenhouse gas emissions per kilowatt-hour."
        ),
    },
]


def _get_or_create_subject(db: Session, user_id: int, name: str, color: str) -> models.Subject:
    subj = (
        db.query(models.Subject)
        .filter(models.Subject.user_id == user_id, models.Subject.name.ilike(name))
        .first()
    )
    if not subj:
        subj = models.Subject(
            user_id=user_id,
            name=name,
            color=color,
            description=f"Study workspace for {name}",
        )
        db.add(subj)
        db.flush()
    return subj


def _content_to_pdf_sections(content: str) -> List[Tuple[str, List[str]]]:
    sections: List[Tuple[str, List[str]]] = []
    cur_heading = "Study Notes"
    cur_paras: List[str] = []
    for block in content.split("\n\n"):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        if lines[0].startswith("#"):
            if cur_paras:
                sections.append((cur_heading, cur_paras))
            cur_heading = lines[0].lstrip("#").strip() or "Section"
            body = " ".join(lines[1:]).strip()
            cur_paras = [body] if body else []
        else:
            cur_paras.append(" ".join(lines))
    if cur_paras:
        sections.append((cur_heading, cur_paras))
    return sections or [("Study Notes", [content])]


def load_sample_notes_for_user(db: Session, user_id: int) -> int:
    """Seed 20 multi-subject uploaded PDF study documents into a user's workspace (idempotent)."""
    ensure_default_subject(db, user_id)
    existing_titles = {
        d.title for d in db.query(models.Document).filter(models.Document.user_id == user_id).all()
    }

    added = 0
    for spec in VERSATILE_SAMPLE_NOTES:
        if spec["title"] in existing_titles:
            continue
        subj = _get_or_create_subject(db, user_id, spec["subject"], spec["color"])
        sections = _content_to_pdf_sections(spec["content"])
        pdf_bytes = build_text_pdf_bytes(spec["title"], sections)
        slug = re.sub(r"[^A-Za-z0-9\-]+", "_", spec["title"]).strip("_")[:50] or "study_notes"
        pdf_filename = f"{slug}.pdf"

        try:
            saved_path = safe_upload_path(UPLOADS_DIR, f"{user_id}_starter", pdf_filename)
            saved_path.write_bytes(pdf_bytes)
            file_path_str = str(saved_path)
        except Exception:
            file_path_str = None

        try:
            extracted_text, page_count = extract_text_from_pdf_bytes(pdf_bytes)
        except Exception:
            extracted_text, page_count = spec["content"], 1

        extracted = extract_chapters_and_topics(spec["content"], doc_title=spec["title"])
        doc = models.Document(
            user_id=user_id,
            subject_id=subj.id,
            module_name=spec["module_name"],
            title=spec["title"],
            filename=pdf_filename,
            file_type="pdf",
            file_path=file_path_str,
            file_blob=pdf_bytes,
            extracted_text=extracted_text,
            extracted_chapters_json=json.dumps(extracted["chapters"]),
            extracted_topics_json=json.dumps(extracted["topics"]),
            word_count=len(extracted_text.split()),
            page_count=page_count,
        )
        db.add(doc)
        sync_document_topics(db, subj.id, spec["module_name"], extracted["topics"])
        added += 1

    if added > 0:
        db.commit()
    return added


def seed_demo_analytics(db: Session, user_id: int) -> dict:
    """Seed 20 multi-subject sample PDFs, 5 previous quizzes with full Q&A reviews, flashcards, notebooks, study plan & chat."""
    load_sample_notes_for_user(db, user_id)
    now = datetime.now(timezone.utc)

    cs = _get_or_create_subject(db, user_id, "Computer Science", "#0284c7")
    bio = _get_or_create_subject(db, user_id, "Biology", "#16a34a")
    phys = _get_or_create_subject(db, user_id, "Physics", "#0d9488")
    math = _get_or_create_subject(db, user_id, "Mathematics", "#4f46e5")
    chem = _get_or_create_subject(db, user_id, "Chemistry", "#ea580c")

    # Seed realistic previous quizzes (each with 3 real questions & full answers_json details for Review + Retake)
    starter_quizzes = [
        {
            "subject_id": cs.id,
            "module_name": "Algorithms & Search",
            "topic_name": "A* Search, BFS & DFS",
            "title": "Previous Quiz: Graph Search & A* Algorithms",
            "difficulty": "Medium",
            "days_ago": 5,
            "time_spent": 165,
            "questions": [
                {
                    "topic": "Breadth-First Search (BFS)",
                    "type": "mcq",
                    "text": "Which data structure does Breadth-First Search (BFS) use to explore vertices level by level?",
                    "options": ["FIFO Queue", "LIFO Stack", "Binary Max-Heap", "Hash Set"],
                    "correct": "FIFO Queue",
                    "given": "FIFO Queue",
                    "explanation": "BFS processes neighbors in first-in, first-out order using a queue.",
                },
                {
                    "topic": "A* Search",
                    "type": "mcq",
                    "text": "In A* search f(n) = g(n) + h(n), when is h(n) called admissible?",
                    "options": [
                        "It never overestimates the true remaining cost to reach the goal",
                        "It always equals zero at every node",
                        "It is larger than g(n) at the root",
                        "It uses negative edge weights",
                    ],
                    "correct": "It never overestimates the true remaining cost to reach the goal",
                    "given": "It never overestimates the true remaining cost to reach the goal",
                    "explanation": "An admissible heuristic ensures A* finds the optimal shortest path.",
                },
                {
                    "topic": "Depth-First Search (DFS)",
                    "type": "true_false",
                    "text": "Depth-First Search guarantees the shortest path in weighted graphs.",
                    "options": ["True", "False"],
                    "correct": "False",
                    "given": "True",
                    "explanation": "DFS explores deeply first and does not account for edge weights or shortest paths.",
                },
            ],
        },
        {
            "subject_id": phys.id,
            "module_name": "Thermodynamics",
            "topic_name": "Entropy & Carnot Efficiency",
            "title": "Previous Quiz: Laws of Thermodynamics",
            "difficulty": "Hard",
            "days_ago": 4,
            "time_spent": 210,
            "questions": [
                {
                    "topic": "First Law of Thermodynamics",
                    "type": "mcq",
                    "text": "According to the First Law of Thermodynamics, internal energy change Delta U equals:",
                    "options": ["Q - W", "Q * W", "W / Q", "T_C / T_H"],
                    "correct": "Q - W",
                    "given": "Q - W",
                    "explanation": "Heat added Q minus work done by the system W equals internal energy change.",
                },
                {
                    "topic": "Carnot Efficiency",
                    "type": "mcq",
                    "text": "What is the maximum theoretical efficiency of a Carnot heat engine between T_H and T_C?",
                    "options": ["1 - (T_C / T_H)", "T_H / T_C", "Q + W", "1 + (T_C / T_H)"],
                    "correct": "1 - (T_C / T_H)",
                    "given": "T_H / T_C",
                    "explanation": "Carnot efficiency equals 1 - (T_C / T_H) with Kelvin temperatures.",
                },
                {
                    "topic": "Entropy",
                    "type": "true_false",
                    "text": "Total entropy of an isolated thermodynamic system can decrease spontaneously.",
                    "options": ["True", "False"],
                    "correct": "False",
                    "given": "True",
                    "explanation": "The Second Law states entropy of an isolated system never decreases.",
                },
            ],
        },
        {
            "subject_id": bio.id,
            "module_name": "Cell Biology",
            "topic_name": "Photosynthesis & Calvin Cycle",
            "title": "Previous Quiz: Cell Biology & Photosynthesis",
            "difficulty": "Medium",
            "days_ago": 3,
            "time_spent": 145,
            "questions": [
                {
                    "topic": "Photosynthesis",
                    "type": "mcq",
                    "text": "Which organelle carries out photosynthesis in plant cells?",
                    "options": ["Chloroplast", "Mitochondrion", "Ribosome", "Golgi apparatus"],
                    "correct": "Chloroplast",
                    "given": "Chloroplast",
                    "explanation": "Chloroplasts contain chlorophyll and thylakoid membranes for photosynthesis.",
                },
                {
                    "topic": "Calvin Cycle",
                    "type": "mcq",
                    "text": "Where inside the chloroplast does the Calvin Cycle fix carbon dioxide?",
                    "options": ["Stroma", "Cristae", "Nucleolus", "Cytoplasm"],
                    "correct": "Stroma",
                    "given": "Cristae",
                    "explanation": "Light-independent Calvin Cycle reactions occur in the chloroplast stroma.",
                },
                {
                    "topic": "Cellular Respiration",
                    "type": "fill_blank",
                    "text": "Cellular respiration breaks down glucose in mitochondria to synthesize ___.",
                    "options": None,
                    "correct": "ATP",
                    "given": "NADPH",
                    "explanation": "Mitochondrial respiration produces ATP energy currency for the cell.",
                },
            ],
        },
        {
            "subject_id": math.id,
            "module_name": "Linear Algebra",
            "topic_name": "Eigenvalues & Matrix Rank",
            "title": "Previous Quiz: Linear Algebra Mastery Check",
            "difficulty": "Medium",
            "days_ago": 2,
            "time_spent": 130,
            "questions": [
                {
                    "topic": "Eigenvalues",
                    "type": "mcq",
                    "text": "Eigenvalues of square matrix A are roots of which equation?",
                    "options": ["det(A - lambda*I) = 0", "A + A^T = 0", "rank(A) = 0", "tr(A) = 1"],
                    "correct": "det(A - lambda*I) = 0",
                    "given": "det(A - lambda*I) = 0",
                    "explanation": "The characteristic equation det(A - lambda*I) = 0 solves for eigenvalues.",
                },
                {
                    "topic": "Matrix Rank",
                    "type": "true_false",
                    "text": "By the Rank-Nullity Theorem, rank(A) + nullity(A) equals the number of columns of A.",
                    "options": ["True", "False"],
                    "correct": "True",
                    "given": "True",
                    "explanation": "Dimension of column space plus null space equals total column count.",
                },
                {
                    "topic": "Eigenvalues",
                    "type": "mcq",
                    "text": "If A*v = lambda*v with nonzero vector v, what is v called?",
                    "options": ["Eigenvector", "Determinant", "Cofactor", "Pivot row"],
                    "correct": "Eigenvector",
                    "given": "Eigenvector",
                    "explanation": "An eigenvector only scales by lambda under transformation A.",
                },
            ],
        },
        {
            "subject_id": chem.id,
            "module_name": "Physical Chemistry",
            "topic_name": "Acids, Bases & Kinetics",
            "title": "Previous Quiz: Chemical Bonding & Kinetics",
            "difficulty": "Easy",
            "days_ago": 1,
            "time_spent": 115,
            "questions": [
                {
                    "topic": "Chemical Bonding",
                    "type": "mcq",
                    "text": "Which type of chemical bond forms by sharing electron pairs between atoms?",
                    "options": ["Covalent bond", "Ionic bond", "Hydrogen bridge", "Metallic lattice only"],
                    "correct": "Covalent bond",
                    "given": "Covalent bond",
                    "explanation": "Covalent bonds share valence electron pairs between nonmetal atoms.",
                },
                {
                    "topic": "Reaction Kinetics",
                    "type": "true_false",
                    "text": "A catalyst speeds up a reaction by lowering its activation energy.",
                    "options": ["True", "False"],
                    "correct": "True",
                    "given": "True",
                    "explanation": "Catalysts provide an alternative reaction pathway with lower activation energy.",
                },
                {
                    "topic": "Acids & Bases",
                    "type": "mcq",
                    "text": "According to Bronsted-Lowry theory, an acid is a:",
                    "options": ["Proton (H+) donor", "Proton acceptor", "Electron donor only", "Salt crystal"],
                    "correct": "Proton (H+) donor",
                    "given": "Proton acceptor",
                    "explanation": "Bronsted-Lowry acids donate H+ ions whereas bases accept H+ ions.",
                },
            ],
        },
    ]

    existing_quiz_titles = {
        q.title for q in db.query(models.Quiz).filter(models.Quiz.user_id == user_id).all()
    }
    for spec in starter_quizzes:
        if spec["title"] in existing_quiz_titles:
            continue
        qz = models.Quiz(
            user_id=user_id,
            subject_id=spec["subject_id"],
            module_name=spec["module_name"],
            topic_name=spec["topic_name"],
            title=spec["title"],
            difficulty=spec["difficulty"],
            question_count=len(spec["questions"]),
            question_types_json=json.dumps(list({q["type"] for q in spec["questions"]})),
            created_at=now - timedelta(days=spec["days_ago"]),
        )
        db.add(qz)
        db.flush()

        correct_cnt = 0
        wrong_cnt = 0
        details = []
        for q_spec in spec["questions"]:
            topic_obj = get_or_create_topic(db, spec["subject_id"], q_spec["topic"], spec["module_name"])
            is_ok = q_spec["given"].strip().lower() == q_spec["correct"].strip().lower()
            if is_ok:
                correct_cnt += 1
            else:
                wrong_cnt += 1

            q_row = models.Question(
                quiz_id=qz.id,
                topic_id=topic_obj.id,
                topic_name=topic_obj.name,
                question_type=q_spec["type"],
                difficulty=spec["difficulty"],
                question_text=q_spec["text"],
                options_json=json.dumps(q_spec["options"]) if q_spec["options"] is not None else "[]",
                correct_answer=q_spec["correct"],
                explanation=q_spec["explanation"],
                attempts=1,
                correct_count=1 if is_ok else 0,
                incorrect_count=0 if is_ok else 1,
                last_revised_at=now - timedelta(days=spec["days_ago"]),
                next_revision_at=now + timedelta(hours=1 if not is_ok else 48),
            )
            db.add(q_row)
            db.flush()

            topic_obj.total_attempts += 1
            if is_ok:
                topic_obj.correct_attempts += 1
            else:
                topic_obj.incorrect_attempts += 1
            topic_obj.accuracy = round((topic_obj.correct_attempts / topic_obj.total_attempts) * 100.0, 1)
            topic_obj.revision_status = compute_revision_status(topic_obj.total_attempts, topic_obj.accuracy)
            topic_obj.last_revised_at = now - timedelta(days=spec["days_ago"])
            topic_obj.next_revision_at = now + timedelta(days=1 if topic_obj.accuracy < 65 else 4)

            db.add(
                models.RevisionHistory(
                    user_id=user_id,
                    topic_id=topic_obj.id,
                    item_type="question",
                    item_id=q_row.id,
                    rating="Correct" if is_ok else "Incorrect",
                    is_correct=is_ok,
                    interval_days=1 if not is_ok else 3,
                    revised_at=now - timedelta(days=spec["days_ago"]),
                    next_revision_at=q_row.next_revision_at,
                )
            )

            details.append({
                "id": q_row.id,
                "topic_name": topic_obj.name,
                "question_type": q_row.question_type,
                "difficulty": q_row.difficulty,
                "question_text": q_row.question_text,
                "options": q_spec["options"] or [],
                "correct_answer": q_row.correct_answer,
                "explanation": q_row.explanation,
                "user_answer": q_spec["given"],
                "is_correct": is_ok,
            })

        total_q = len(spec["questions"])
        score_pct = round((correct_cnt / total_q) * 100.0, 1)
        db.add(
            models.QuizResult(
                quiz_id=qz.id,
                user_id=user_id,
                subject_id=spec["subject_id"],
                score_percent=score_pct,
                correct_answers=correct_cnt,
                wrong_answers=wrong_cnt,
                total_questions=total_q,
                answers_json=json.dumps(details),
                time_spent_seconds=spec["time_spent"],
                completed_at=now - timedelta(days=spec["days_ago"]),
            )
        )

    existing_sessions = db.query(models.StudySession).filter(models.StudySession.user_id == user_id).count()
    if existing_sessions < 4:
        activities = [
            (cs.id, "reading", 45, 5, "Reviewed Graph Search & A* PDF notes"),
            (bio.id, "summary", 30, 4, "Summarized Photosynthesis & Cellular Respiration"),
            (cs.id, "quiz", 25, 3, "Completed Graph Search & A* previous quiz"),
            (phys.id, "flashcards", 20, 2, "Reviewed Thermodynamics flashcards"),
            (math.id, "notebook", 35, 1, "Studied Linear Algebra Concept Notebook"),
            (chem.id, "quiz", 20, 0, "Completed Chemical Bonding & Kinetics check"),
        ]
        for subj_id, act, mins, days_ago, note in activities:
            db.add(
                models.StudySession(
                    user_id=user_id,
                    subject_id=subj_id,
                    activity_type=act,
                    duration_minutes=mins,
                    notes=note,
                    started_at=now - timedelta(days=days_ago),
                    created_at=now - timedelta(days=days_ago),
                )
            )

    existing_cards = db.query(models.Flashcard).filter(models.Flashcard.user_id == user_id).count()
    if existing_cards < 4:
        starter_cards = [
            (cs.id, "Algorithms & Search", "A* Search", "What is the evaluation function in A* Search?", "f(n) = g(n) + h(n), combining path cost g(n) and admissible heuristic h(n).", "Medium", False),
            (bio.id, "Cell Biology", "Calvin Cycle", "Where in the chloroplast does the Calvin Cycle occur?", "In the stroma, fixing CO2 into glucose using ATP and NADPH.", "Medium", True),
            (phys.id, "Thermodynamics", "Carnot Efficiency", "What is the formula for maximum Carnot efficiency?", "1 - (T_C / T_H), where temperatures are measured in Kelvin.", "Hard", True),
            (math.id, "Linear Algebra", "Eigenvalues", "How are eigenvalues of matrix A calculated?", "By solving the characteristic equation det(A - lambda*I) = 0.", "Medium", False),
            (chem.id, "Physical Chemistry", "Reaction Kinetics", "How does a catalyst accelerate a chemical reaction?", "It lowers the activation energy barrier without being consumed.", "Easy", True),
            (cs.id, "Operating Systems", "Deadlocks", "Name the four Coffman conditions for deadlock.", "Mutual exclusion, hold and wait, no preemption, and circular wait.", "Hard", False),
        ]
        for subj_id, mod, topic_n, front, back, diff, fav in starter_cards:
            t = get_or_create_topic(db, subj_id, topic_n, mod)
            db.add(
                models.Flashcard(
                    user_id=user_id,
                    subject_id=subj_id,
                    topic_id=t.id,
                    module_name=mod,
                    topic_name=topic_n,
                    front=front,
                    back=back,
                    difficulty=diff,
                    ease_rating="Difficult" if fav else "Medium",
                    is_favorite=fav,
                )
            )

    existing_notebooks = db.query(models.ConceptNotebook).filter(models.ConceptNotebook.user_id == user_id).count()
    if existing_notebooks == 0:
        starter_nbs = [
            (
                phys.id,
                "Thermodynamics — Starter Concept Notebook",
                "Laws of Thermodynamics & Heat Engines",
                "First Law of Thermodynamics: Energy cannot be created or destroyed, only transformed. Carnot Efficiency: 1 - (T_C / T_H).",
                4,
                3,
            ),
            (
                math.id,
                "Bayes Theorem — Intuition & Real-World Notebook",
                "Bayes Theorem & Conditional Probability",
                "Bayes Theorem updates prior beliefs using observed likelihoods: P(A|B) = P(B|A)*P(A) / P(B).",
                5,
                2,
            ),
        ]
        for subj_id, nb_title, nb_topic, nb_src, ex_lvl, th_lvl in starter_nbs:
            starter_prefs = {
                "real_world_examples": ex_lvl,
                "theory_depth": th_lvl,
                "simplicity_level": "simple",
                "learning_style": "analogies",
                "custom_instruction": "Show clear everyday examples alongside key principles.",
            }
            sections = GeminiService()._build_local_notebook(
                topic=nb_topic,
                subject_name="Physics" if subj_id == phys.id else "Mathematics",
                source_text=nb_src,
                preferences=starter_prefs,
            )
            db.add(
                models.ConceptNotebook(
                    user_id=user_id,
                    subject_id=subj_id,
                    title=nb_title,
                    topic=nb_topic,
                    preferences_json=json.dumps(starter_prefs),
                    sections_json=json.dumps(sections),
                    refinements_json=json.dumps([]),
                    ai_provider="local-fallback",
                    created_at=now,
                    updated_at=now,
                )
            )

    existing_plans = db.query(models.StudyPlan).filter(models.StudyPlan.user_id == user_id).count()
    if existing_plans == 0:
        exam_dt = (now + timedelta(days=14)).strftime("%Y-%m-%d")
        tasks = generate_study_tasks(
            exam_date_str=exam_dt,
            subjects_or_modules=["Physics", "Biology", "Computer Science", "Mathematics"],
            topics=[
                {"topic": "Carnot Efficiency", "module": "Physics", "priority": "High"},
                {"topic": "Calvin Cycle", "module": "Biology", "priority": "High"},
                {"topic": "A* Search", "module": "Computer Science", "priority": "Medium"},
                {"topic": "Eigenvalues", "module": "Mathematics", "priority": "Medium"},
            ],
            daily_hours=2.5,
            preferences={"session_minutes": 45, "preferred_time": "Evening (6:00 PM)", "reminders": True},
            weak_topic_names={"Carnot Efficiency", "Calvin Cycle"},
        )
        if tasks:
            tasks[0]["status"] = "completed"
            tasks[0]["completed_at"] = (now - timedelta(days=1)).isoformat()
        db.add(
            models.StudyPlan(
                user_id=user_id,
                subject_id=phys.id,
                title="Multi-Subject Starter Revision Plan",
                exam_date=exam_dt,
                daily_hours=2.5,
                subjects_json=json.dumps(["Physics", "Biology", "Computer Science", "Mathematics"]),
                preferences_json=json.dumps({"session_minutes": 45, "preferred_time": "Evening (6:00 PM)", "reminders": True}),
                tasks_json=json.dumps(tasks),
            )
        )

    existing_msgs = db.query(models.ChatMessage).filter(models.ChatMessage.user_id == user_id).count()
    if existing_msgs == 0:
        db.add(
            models.ChatMessage(
                user_id=user_id,
                session_id="default",
                role="user",
                mode="simple",
                message="What is Entropy in simple words?",
                sources_json="[]",
                beyond_notes=False,
                created_at=now - timedelta(days=1),
            )
        )
        db.add(
            models.ChatMessage(
                user_id=user_id,
                session_id="default",
                role="assistant",
                mode="simple",
                message="From your stored PDF **Laws of Thermodynamics & Heat Engines**: Entropy measures microscopic disorder and how spread out thermal energy is in a system. By the Second Law of Thermodynamics, total entropy of an isolated system never decreases.",
                sources_json=json.dumps([
                    {
                        "document_title": "Laws of Thermodynamics & Heat Engines",
                        "module_name": "Thermodynamics",
                        "section": "Second Law & Entropy",
                        "snippet": "Entropy measures microscopic disorder and energy dispersal across accessible microstates.",
                    }
                ]),
                beyond_notes=False,
                created_at=now - timedelta(days=1),
            )
        )

    db.commit()
    return {"status": "ok", "message": "20 uploaded PDFs, previous quizzes, flashcards, concept notebooks, and study plan loaded."}


def _seed_sample_doc_for_user(
    db: Session,
    user_id: int,
    spec: dict,
    created_at: datetime,
) -> models.Document:
    subj = _get_or_create_subject(db, user_id, spec["subject"], spec["color"])
    sections = _content_to_pdf_sections(spec["content"])
    pdf_bytes = build_text_pdf_bytes(spec["title"], sections)
    slug = re.sub(r"[^A-Za-z0-9\-]+", "_", spec["title"]).strip("_")[:50] or "study_notes"
    pdf_filename = f"{slug}.pdf"
    dest_path = safe_upload_path(UPLOADS_DIR, f"{user_id}_cohort", pdf_filename)
    try:
        dest_path.write_bytes(pdf_bytes)
    except Exception:
        pass
    meta = extract_chapters_and_topics(spec["content"], [], doc_title=spec["title"])
    doc = models.Document(
        user_id=user_id,
        subject_id=subj.id,
        module_name=spec["module_name"],
        title=spec["title"],
        filename=pdf_filename,
        file_type="pdf",
        file_path=str(dest_path),
        file_blob=pdf_bytes,
        extracted_text=spec["content"],
        extracted_chapters_json=json.dumps(meta["chapters"]),
        extracted_topics_json=json.dumps(meta["topics"]),
        word_count=len(spec["content"].split()),
        page_count=1,
        created_at=created_at,
    )
    db.add(doc)
    db.flush()
    sync_document_topics(db, subj.id, spec["module_name"], meta["topics"])
    return doc


def _seed_sample_quiz_attempt(
    db: Session,
    user_id: int,
    subject_id: int,
    module_name: str,
    title: str,
    difficulty: str,
    questions_spec: List[dict],
    completed_at: datetime,
    time_spent: int = 120,
) -> None:
    qz = models.Quiz(
        user_id=user_id,
        subject_id=subject_id,
        module_name=module_name,
        topic_name=questions_spec[0]["topic"],
        title=title,
        difficulty=difficulty,
        question_count=len(questions_spec),
        question_types_json='["mcq"]',
        created_at=completed_at,
    )
    db.add(qz)
    db.flush()

    correct_cnt = 0
    wrong_cnt = 0
    details = []
    for q_spec in questions_spec:
        topic_obj = get_or_create_topic(db, subject_id, q_spec["topic"], module_name)
        is_ok = q_spec["given"].strip().lower() == q_spec["correct"].strip().lower()
        if is_ok:
            correct_cnt += 1
        else:
            wrong_cnt += 1
        q_row = models.Question(
            quiz_id=qz.id,
            topic_id=topic_obj.id,
            topic_name=topic_obj.name,
            question_type="mcq",
            difficulty=difficulty,
            question_text=q_spec["text"],
            options_json=json.dumps(q_spec["options"]),
            correct_answer=q_spec["correct"],
            explanation=q_spec["explanation"],
            attempts=1,
            correct_count=1 if is_ok else 0,
            incorrect_count=0 if is_ok else 1,
            last_revised_at=completed_at,
        )
        db.add(q_row)
        db.flush()
        topic_obj.total_attempts += 1
        if is_ok:
            topic_obj.correct_attempts += 1
        else:
            topic_obj.incorrect_attempts += 1
        topic_obj.accuracy = round((topic_obj.correct_attempts / topic_obj.total_attempts) * 100.0, 1)
        topic_obj.revision_status = compute_revision_status(topic_obj.total_attempts, topic_obj.accuracy)
        topic_obj.last_revised_at = completed_at
        details.append({
            "id": q_row.id,
            "topic_name": topic_obj.name,
            "question_type": "mcq",
            "difficulty": difficulty,
            "question_text": q_row.question_text,
            "options": q_spec["options"],
            "correct_answer": q_row.correct_answer,
            "explanation": q_row.explanation,
            "user_answer": q_spec["given"],
            "is_correct": is_ok,
        })

    total_q = len(questions_spec)
    score_pct = round((correct_cnt / total_q) * 100.0, 1)
    db.add(
        models.QuizResult(
            quiz_id=qz.id,
            user_id=user_id,
            subject_id=subject_id,
            score_percent=score_pct,
            correct_answers=correct_cnt,
            wrong_answers=wrong_cnt,
            total_questions=total_q,
            answers_json=json.dumps(details),
            time_spent_seconds=time_spent,
            completed_at=completed_at,
        )
    )


def seed_sample_cohort_for_admin(db: Session) -> dict:
    """Create 4 realistic showcase student accounts so Admin Dashboard highlights student details & marks."""
    now = datetime.now(timezone.utc)
    demo_pw_hash = hash_password("StudyBuddyDemo2026!")

    cohort_specs = [
        {
            "username": "ananya_cs",
            "name": "Ananya Sharma",
            "email": "ananya.cs@studybuddy.local",
            "goal": 3.5,
            "note_indices": [0, 5, 3],
            "quiz": {
                "title": "Algorithms & Graph Search Assessment",
                "difficulty": "Hard",
                "days_ago": 1,
                "questions": [
                    {
                        "topic": "Breadth-First Search (BFS)",
                        "text": "Which data structure does BFS use to traverse graph levels?",
                        "options": ["FIFO Queue", "LIFO Stack", "Min Heap", "Hash Set"],
                        "correct": "FIFO Queue",
                        "given": "FIFO Queue",
                        "explanation": "BFS explores neighbors level-by-level with a FIFO queue.",
                    },
                    {
                        "topic": "A* Heuristic Search",
                        "text": "What condition guarantees A* finds an optimal path?",
                        "options": ["Admissible heuristic", "Random branching", "Zero depth limit", "BFS tie-break"],
                        "correct": "Admissible heuristic",
                        "given": "Admissible heuristic",
                        "explanation": "An admissible heuristic never overestimates true remaining cost.",
                    },
                    {
                        "topic": "Eigenvalues and Eigenvectors",
                        "text": "Eigenvalues are the roots of which matrix polynomial?",
                        "options": ["det(A - lambda*I) = 0", "trace(A + I) = 0", "A^T = -A", "rank(A) = 0"],
                        "correct": "det(A - lambda*I) = 0",
                        "given": "det(A - lambda*I) = 0",
                        "explanation": "Solving det(A - lambda*I) = 0 gives eigenvalues.",
                    },
                ],
            },
            "notebook": ("Graph Search & A* Intuition", "A* Heuristic Search"),
            "sessions": [("reading", 75, 2, "Uploaded Graph Search & Trees PDFs"), ("quiz", 35, 1, "Completed Algorithms Assessment")],
            "cards": 4,
            "has_plan": True,
        },
        {
            "username": "rohan_phy",
            "name": "Rohan Verma",
            "email": "rohan.phy@studybuddy.local",
            "goal": 2.5,
            "note_indices": [2, 12],
            "quiz": {
                "title": "Thermodynamics & Classical Mechanics Quiz",
                "difficulty": "Medium",
                "days_ago": 2,
                "questions": [
                    {
                        "topic": "First Law of Thermodynamics",
                        "text": "According to the First Law, internal energy change equals:",
                        "options": ["Q - W", "Q + P", "T_C / T_H", "m * a"],
                        "correct": "Q - W",
                        "given": "Q - W",
                        "explanation": "Delta U = Q - W relates heat added and work done.",
                    },
                    {
                        "topic": "Carnot Efficiency",
                        "text": "Which ratio sets maximum Carnot engine efficiency 1 - (T_C / T_H)?",
                        "options": ["Cold to hot Kelvin temperatures", "Mass to volume", "Force to area", "Work to charge"],
                        "correct": "Cold to hot Kelvin temperatures",
                        "given": "Cold to hot Kelvin temperatures",
                        "explanation": "Carnot efficiency depends on absolute reservoir temperatures.",
                    },
                    {
                        "topic": "Work and Kinetic Energy",
                        "text": "Mechanical work equals the net change in which quantity?",
                        "options": ["Kinetic energy", "Entropy", "Specific heat", "Momentum squared"],
                        "correct": "Kinetic energy",
                        "given": "Entropy",
                        "explanation": "The work-energy theorem equates net work with change in kinetic energy.",
                    },
                ],
            },
            "notebook": ("Thermodynamics Real-World Guide", "Laws of Thermodynamics"),
            "sessions": [("reading", 55, 3, "Studied Thermodynamics Laws"), ("notebook", 40, 1, "Refined Thermodynamics Concept Notebook")],
            "cards": 2,
            "has_plan": False,
        },
        {
            "username": "priya_bio",
            "name": "Priya Nair",
            "email": "priya.bio@studybuddy.local",
            "goal": 2.0,
            "note_indices": [1, 11],
            "quiz": {
                "title": "Cell Biology & Genetics Check",
                "difficulty": "Medium",
                "days_ago": 1,
                "questions": [
                    {
                        "topic": "Calvin Cycle",
                        "text": "Where in the chloroplast does the Calvin Cycle take place?",
                        "options": ["Stroma", "Mitochondrial matrix", "Nucleolus", "Ribosome"],
                        "correct": "Stroma",
                        "given": "Mitochondrial matrix",
                        "explanation": "The Calvin Cycle fixes CO2 inside the chloroplast stroma.",
                    },
                    {
                        "topic": "DNA Structure & Replication",
                        "text": "Which base pairs with Adenine (A) in double-stranded DNA?",
                        "options": ["Thymine (T)", "Cytosine (C)", "Guanine (G)", "Uracil (U)"],
                        "correct": "Thymine (T)",
                        "given": "Cytosine (C)",
                        "explanation": "A pairs with T and C pairs with G in DNA.",
                    },
                    {
                        "topic": "Photosynthesis Overview",
                        "text": "Which organelle performs photosynthesis in plant cells?",
                        "options": ["Chloroplast", "Golgi body", "Lysosome", "Centriole"],
                        "correct": "Chloroplast",
                        "given": "Chloroplast",
                        "explanation": "Chloroplasts capture solar energy via chlorophyll.",
                    },
                ],
            },
            "notebook": None,
            "sessions": [("reading", 45, 2, "Reviewed Biology & Genetics PDFs"), ("quiz", 25, 1, "Attempted Cell Biology Check")],
            "cards": 2,
            "has_plan": False,
        },
        {
            "username": "kabir_math",
            "name": "Kabir Patel",
            "email": "kabir.math@studybuddy.local",
            "goal": 2.0,
            "note_indices": [],
            "quiz": None,
            "notebook": None,
            "sessions": [],
            "cards": 0,
            "has_plan": False,
        },
    ]

    created = 0
    for idx, spec in enumerate(cohort_specs):
        existing = db.query(models.User).filter(models.User.username == spec["username"]).first()
        if existing:
            continue
        user = models.User(
            username=spec["username"],
            name=spec["name"],
            email=spec["email"],
            role="student",
            is_active=True,
            password_hash=demo_pw_hash,
            daily_study_goal_hours=spec["goal"],
            preferred_theme="light",
            created_at=now - timedelta(days=5 - idx),
        )
        db.add(user)
        db.flush()
        default_subj = ensure_default_subject(db, user.id)

        first_doc = None
        for n_i in spec["note_indices"]:
            d = _seed_sample_doc_for_user(db, user.id, VERSATILE_SAMPLE_NOTES[n_i], now - timedelta(days=3 - idx))
            if first_doc is None:
                first_doc = d

        target_subj_id = first_doc.subject_id if first_doc else default_subj.id
        if spec["quiz"]:
            qz = spec["quiz"]
            _seed_sample_quiz_attempt(
                db,
                user.id,
                target_subj_id,
                "Core Study",
                qz["title"],
                qz["difficulty"],
                qz["questions"],
                now - timedelta(days=qz["days_ago"]),
            )

        if spec["notebook"]:
            nb_title, nb_topic = spec["notebook"]
            prefs = {
                "real_world_examples": 4,
                "theory_depth": 3,
                "simplicity_level": "simple",
                "learning_style": "analogies",
            }
            sections = GeminiService()._build_local_notebook(nb_topic, "Core Study", nb_topic, prefs)
            db.add(
                models.ConceptNotebook(
                    user_id=user.id,
                    subject_id=target_subj_id,
                    title=nb_title,
                    topic=nb_topic,
                    preferences_json=json.dumps(prefs),
                    sections_json=json.dumps(sections),
                    refinements_json=json.dumps([{"instruction": "Added clear real-world analogies"}]),
                    ai_provider="local-fallback",
                    created_at=now - timedelta(days=2),
                    updated_at=now - timedelta(hours=8),
                )
            )

        for act, mins, d_ago, note_txt in spec["sessions"]:
            db.add(
                models.StudySession(
                    user_id=user.id,
                    subject_id=target_subj_id,
                    activity_type=act,
                    duration_minutes=mins,
                    notes=note_txt,
                    started_at=now - timedelta(days=d_ago),
                    created_at=now - timedelta(days=d_ago),
                )
            )

        for c_i in range(spec["cards"]):
            db.add(
                models.Flashcard(
                    user_id=user.id,
                    subject_id=target_subj_id,
                    module_name="Core Study",
                    topic_name=spec["name"].split()[0] + f" Topic {c_i + 1}",
                    front=f"Key concept #{c_i + 1} from {spec['name']}'s notes?",
                    back="Reviewed summary definition and formula from stored PDF.",
                    difficulty="Medium",
                    ease_rating="Difficult" if spec["username"] == "priya_bio" else "Easy",
                    is_favorite=(c_i == 0),
                )
            )

        if spec["has_plan"]:
            exam_dt = (now + timedelta(days=10)).strftime("%Y-%m-%d")
            tasks = generate_study_tasks(
                exam_date_str=exam_dt,
                subjects_or_modules=["Computer Science", "Mathematics"],
                topics=[{"topic": "A* Heuristic Search", "module": "Algorithms", "priority": "High"}],
                daily_hours=spec["goal"],
                preferences={"session_minutes": 45},
                weak_topic_names=set(),
            )
            if tasks:
                tasks[0]["status"] = "completed"
            db.add(
                models.StudyPlan(
                    user_id=user.id,
                    subject_id=target_subj_id,
                    title=f"{spec['name'].split()[0]}'s Exam Revision Plan",
                    exam_date=exam_dt,
                    daily_hours=spec["goal"],
                    subjects_json=json.dumps(["Computer Science", "Mathematics"]),
                    preferences_json=json.dumps({"session_minutes": 45}),
                    tasks_json=json.dumps(tasks),
                )
            )

        created += 1

    db.commit()
    return {"status": "ok", "created": created, "total_sample_students": len(cohort_specs)}
