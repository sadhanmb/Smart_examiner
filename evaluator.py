# evaluator.py
"""
SmartExaminer evaluation engine (complete)
- SBERT similarity (all-MiniLM-L6-v2)
- NLI (roberta-large-mnli)
- Keyword extraction (KeyBERT)
- Robust coverage matching (handles acronyms, token-order differences)
- Robust Big-O detection (avoids false matches like 'OOP')
- Fused scoring with penalty for incorrect/missing complexity
- Structured feedback: messages, missed_points, incorrect_points, big_o, internal_summary
"""

from sentence_transformers import SentenceTransformer, util
from transformers import pipeline
from keybert import KeyBERT
import re
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------------------------
# MODEL LOADING (global)
# ---------------------------
print("Loading models... (first time may take a minute)")
sbert = SentenceTransformer('all-MiniLM-L6-v2')            # fast & small
# NLI: roberta-large-mnli (CPU device -1); consider distilroberta-base-mnli for lighter CPU use
nli = pipeline("text-classification", model="roberta-large-mnli", device=-1)
kw_model = KeyBERT(model=sbert)
print("Models loaded successfully!")

# ---------------------------
# TEXT CLEANING
# ---------------------------
def normalize_text(t: str):
    if not t:
        return ""
    # keep parentheses for O(...) detection; preserve alphanumerics and spaces
    t = t.lower()
    t = t.replace('-', ' ')
    t = re.sub(r'[^a-z0-9\s\(\)]', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t

# ---------------------------
# SIMILARITY (SBERT)
# ---------------------------
def similarity_score(model_ans, student_ans):
    model_ans = normalize_text(model_ans)
    student_ans = normalize_text(student_ans)
    emb1 = sbert.encode(model_ans, convert_to_tensor=True)
    emb2 = sbert.encode(student_ans, convert_to_tensor=True)
    sim = util.cos_sim(emb1, emb2).item()
    sim = max(min(sim, 1.0), -1.0)
    return float(sim)

# ---------------------------
# NLI CHECK
# ---------------------------
def nli_scores(model_ans, student_ans):
    model_ans = normalize_text(model_ans)
    student_ans = normalize_text(student_ans)
    try:
        res = nli({"text": model_ans, "text_pair": student_ans})
    except Exception:
        res = nli(f"{model_ans} </s></s> {student_ans}")

    if isinstance(res, list) and isinstance(res[0], dict):
        label = res[0]['label']
        score = float(res[0]['score'])
    elif isinstance(res, dict) and 'label' in res:
        label = res['label']
        score = float(res['score'])
    else:
        label = 'NEUTRAL'
        score = 0.0
    return label, score

# ---------------------------
# KEYWORD EXTRACTION (KeyBERT)
# ---------------------------
def extract_keywords(model_ans, top_n=6):
    t = normalize_text(model_ans)
    if not t:
        return []
    kws = kw_model.extract_keywords(t, keyphrase_ngram_range=(1,2),
                                    stop_words='english', top_n=top_n)
    return [kw for kw, _ in kws]

# ---------------------------
# UPDATED: KEYWORD COVERAGE (robust)
# ---------------------------
def coverage_score(model_ans, student_ans, top_n=6):
    """
    Improved coverage check:
    - Exact phrase match OR all tokens present OR acronym match OR model-level acronyms match.
    Returns (coverage_float, keywords_list, found_keywords_list)
    """
    kws = extract_keywords(model_ans, top_n=top_n)
    s = normalize_text(student_ans)
    s_tokens = set(s.split())

    # collect explicit acronyms in model answer like "OOP"
    model_acronyms = []
    for m in re.findall(r'\b([A-Z]{2,6})\b', model_ans):
        if len(m) >= 2:
            model_acronyms.append(m.lower())
    for m in re.findall(r'\(\s*([A-Za-z]{2,6})\s*\)', model_ans):
        if len(m) >= 2 and m.lower() not in model_acronyms:
            model_acronyms.append(m.lower())

    found = 0
    found_keywords = []

    for k in kws:
        k_norm = normalize_text(k)
        if not k_norm:
            continue

        # 1) exact phrase present
        if k_norm in s:
            found += 1
            found_keywords.append(k)
            continue

        # 2) all tokens of keyword present in student's tokens
        k_tokens = [t for t in k_norm.split() if t]
        if k_tokens and all(tok in s_tokens for tok in k_tokens):
            found += 1
            found_keywords.append(k)
            continue

        # 3) acronym from keyword (first letters) present
        if len(k_tokens) >= 2:
            acronym = ''.join(tok[0] for tok in k_tokens if tok[0].isalpha()).lower()
            if acronym and (acronym in s.split() or acronym in s):
                found += 1
                found_keywords.append(k)
                continue

        # 4) explicit model-level acronym matches student text
        matched_acro = False
        for a in model_acronyms:
            if a and (a in s.split() or a in s):
                found += 1
                found_keywords.append(k)
                matched_acro = True
                break
        if matched_acro:
            continue

        # 5) short token fallback
        if len(k_norm) <= 4 and k_norm in s:
            found += 1
            found_keywords.append(k)
            continue

    cov = found / max(1, len(kws))
    return cov, kws, found_keywords

# ---------------------------
# UPDATED: MISSING KEYWORD DETECTION (consistent)
# ---------------------------
def _detect_missing_keywords(model_ans: str, student_ans: str, kws_list):
    """
    Return list of keywords likely missing from student's answer using same heuristics as coverage_score.
    """
    s = normalize_text(student_ans)
    s_tokens = set(s.split())

    # model-level acronyms
    model_acronyms = []
    for m in re.findall(r'\b([A-Z]{2,6})\b', model_ans):
        if len(m) >= 2:
            model_acronyms.append(m.lower())
    for m in re.findall(r'\(\s*([A-Za-z]{2,6})\s*\)', model_ans):
        if len(m) >= 2 and m.lower() not in model_acronyms:
            model_acronyms.append(m.lower())

    missing = []
    for kw in kws_list:
        k = normalize_text(kw)
        if not k:
            continue
        k_tokens = [t for t in k.split() if t]

        present = False
        if k in s:
            present = True
        elif k_tokens and all(tok in s_tokens for tok in k_tokens):
            present = True
        elif len(k_tokens) >= 2:
            acronym = ''.join(tok[0] for tok in k_tokens if tok[0].isalpha()).lower()
            if acronym and (acronym in s.split() or acronym in s):
                present = True
        if not present:
            for a in model_acronyms:
                if a and (a in s.split() or a in s):
                    present = True
                    break

        if not present:
            # guard: avoid reporting trivial very short tokens
            if len(k) > 2:
                missing.append(kw)
    return missing

# ---------------------------
# Robust Big-O detection (avoid OOP false positives)
# ---------------------------
_BIG_O_RE = re.compile(r'o\(\s*([^)]+?)\s*\)', flags=re.IGNORECASE)
_ALGO_CONTEXT_RE = re.compile(r'\b(time|complexit|runtime|average|worst|best|linear|constant)\b', flags=re.IGNORECASE)

def _find_big_o(text: str):
    """
    Detect Big-O only when it looks like a complexity:
    - explicit 'n', 'log', digits, '^'/'**', or algorithmic context words
    - avoids matching acronyms like 'OOP' or generic parentheses
    """
    if not text:
        return None
    t = text.lower()

    # direct 'n log n' variants
    if re.search(r'\bn\s*log\s*n\b', t):
        return 'O(n log n)'

    # find explicit O(...) and validate inside
    m = _BIG_O_RE.search(t)
    if m:
        inside = m.group(1).strip()
        # require inside to contain complexity-like tokens (n/log/digits/power) OR context words nearby
        if re.search(r'\bn\b|\blog\b|\d|\^|\*\*', inside) or re.search(_ALGO_CONTEXT_RE, t):
            # normalize common forms
            if re.search(r'n\s*log\s*n|nlogn', inside):
                return 'O(n log n)'
            exp = re.search(r'n\s*(?:\^\s*|\*\*\s*)(\d+)', inside)
            if exp:
                return f'O(n^{exp.group(1)})'
            if re.search(r'\b1\b', inside):
                return 'O(1)'
            if re.search(r'\bn\b', inside):
                return 'O(n)'
            # fallback: normalized raw inside if it contains digits or power tokens
            inside_norm = re.sub(r'\s+', ' ', inside)
            return 'O(' + inside_norm + ')'
        else:
            # likely an acronym or non-complexity phrase (avoid false positive)
            return None

    # no explicit O(...). If algorithmic context present, infer from words like 'linear' or 'constant'
    if re.search(_ALGO_CONTEXT_RE, t):
        if re.search(r'\blinear\b', t):
            return 'O(n)'
        if re.search(r'\bconstant\b', t):
            return 'O(1)'

    return None

def _compare_big_o(model_ans: str, student_ans: str):
    mo = _find_big_o(model_ans)
    so = _find_big_o(student_ans)
    if not mo and not so:
        return {"type": "none", "model": None, "student": None, "message": None}
    if mo and not so:
        msg = f"You forgot to mention the time complexity ({mo})."
        return {"type": "missing", "model": mo, "student": None, "message": msg}
    if mo and so:
        nm = mo.lower().replace(' ', '')
        ns = so.lower().replace(' ', '')
        if nm == ns:
            return {"type": "correct", "model": mo, "student": so, "message": f"Time complexity mentioned correctly as {so}."}
        else:
            msg = f"You wrote {so} but expected {mo}. Please correct the complexity."
            return {"type": "incorrect", "model": mo, "student": so, "message": msg}
    return {"type": "none", "model": mo, "student": so, "message": None}

# ---------------------------
# Incorrect claim heuristics
# ---------------------------
def _detect_incorrect_claims(model_ans: str, student_ans: str, nli_label: str, nli_score: float):
    msgs = []
    if nli_label == "CONTRADICTION" and nli_score >= 0.6:
        msgs.append("Some statements contradict the expected answer. Re-check core facts/definitions.")
    return msgs

# ---------------------------
# Fused scoring (with penalty for Big-O errors)
# ---------------------------
def fused_score(sim, nli_label, nli_score, cov, big_o_result=None):
    sim_norm = (sim + 1) / 2 if -1 <= sim <= 1 else sim
    entail_val = nli_score if nli_label == 'ENTAILMENT' else 0.0
    contradiction_penalty = nli_score if nli_label == 'CONTRADICTION' else 0.0

    # exact-match override
    if sim_norm >= 0.995 and nli_label == 'ENTAILMENT' and cov >= 0.95:
        base = 1.0
    else:
        w_sim, w_entail, w_cov = 0.45, 0.35, 0.20
        base = w_sim * sim_norm + w_entail * entail_val + w_cov * cov - 0.1 * contradiction_penalty
        base = max(0.0, min(base, 1.0))

    penalty = 0.0
    if big_o_result and isinstance(big_o_result, dict):
        if big_o_result.get("type") == "incorrect":
            penalty += 0.20  # tunable: incorrect complexity penalty
        elif big_o_result.get("type") == "missing":
            penalty += 0.10  # tunable: missing complexity penalty

    final = max(0.0, base - penalty)
    return final

# ---------------------------
# Structured feedback generator
# ---------------------------
def generate_feedback(model_answer: str, student_answer: str, eval_out: dict):
    sim = eval_out.get("similarity", 0.0)
    nli_label = eval_out.get("nli_label", "NEUTRAL")
    nli_score = eval_out.get("nli_score", 0.0)
    cov = eval_out.get("coverage", 0.0)
    kws = eval_out.get("keywords", []) or []
    found = eval_out.get("found_keywords", []) or []

    messages = []
    missed_points = []
    incorrect_points = []

    # Big-O check
    bo = _compare_big_o(model_answer, student_answer)
    if bo and bo.get("type") == "missing":
        missed_points.append(bo.get("message"))
        messages.append("You missed a key detail: time complexity.")
    elif bo and bo.get("type") == "incorrect":
        incorrect_points.append(bo.get("message"))
        messages.append("Time complexity appears incorrect (see details below).")
    elif bo and bo.get("type") == "correct":
        messages.append(bo.get("message"))

    # Missing keywords (avoid Big-O duplicates)
    missing = _detect_missing_keywords(model_answer, student_answer, kws)
    missing = [m for m in missing if 'o(' not in (m or '').lower()]
    if missing:
        missed_points.extend([f"Missing concept/key: {m}" for m in missing])
        messages.append("Missing key concepts: " + ", ".join(missing[:6]))

    # NLI contradictions
    incorrect_msgs = _detect_incorrect_claims(model_answer, student_answer, nli_label, nli_score)
    if incorrect_msgs:
        incorrect_points.extend(incorrect_msgs)
        messages.append("Some statements appear to contradict the expected answer.")

    # Coverage and similarity guidance
    if cov < 0.5:
        messages.append("Coverage is low — add core points.")
    elif cov < 0.8:
        messages.append("Coverage is moderate — add 1–2 key points or an example.")

    if sim < 0.35:
        messages.append("Answer seems off-topic or too short.")
    elif sim < 0.7:
        messages.append("Answer partially matches; improve phrasing/keywords.")

    if len(student_answer.strip().split()) < 8:
        messages.insert(0, "Answer is very short — expand with 2–3 sentences including key points.")

    internal = f"sim={sim:.3f}, nli={nli_label}({nli_score:.2f}), cov={cov:.2f}, found={len(found)}/{len(kws)}"

    if not messages:
        messages.append("Good attempt. Add small clarifications to improve the answer.")

    return {
        "messages": messages,
        "missed_points": missed_points,
        "incorrect_points": incorrect_points,
        "big_o": bo,
        "internal_summary": internal
    }

# ---------------------------
# Evaluate a student answer
# ---------------------------
def evaluate_answer(model_answer, student_answer):
    # blank/very short
    if not isinstance(student_answer, str) or len(student_answer.strip()) == 0:
        out = {
            "similarity": 0.0,
            "nli_label": "NEUTRAL",
            "nli_score": 0.0,
            "coverage": 0.0,
            "keywords": [],
            "found_keywords": [],
            "final_score_0_1": 0.0,
            "marks_out_of_10": 0.0
        }
        out["feedback"] = generate_feedback(model_answer, student_answer, out)
        return out

    # normalized exact equality -> perfect
    norm_model = normalize_text(model_answer)
    norm_student = normalize_text(student_answer)
    if norm_model and norm_model == norm_student:
        kws = extract_keywords(model_answer)
        out = {
            "similarity": 1.0,
            "nli_label": "ENTAILMENT",
            "nli_score": 1.0,
            "coverage": 1.0,
            "keywords": kws,
            "found_keywords": kws,
            "final_score_0_1": 1.0,
            "marks_out_of_10": 10.0
        }
        out["feedback"] = generate_feedback(model_answer, student_answer, out)
        return out

    # full pipeline
    sim = similarity_score(model_answer, student_answer)
    nli_label, nli_score = nli_scores(model_answer, student_answer)
    cov, kws, found = coverage_score(model_answer, student_answer)
    big_o_result = _compare_big_o(model_answer, student_answer)
    fused = fused_score(sim, nli_label, nli_score, cov, big_o_result=big_o_result)

    out = {
        "similarity": sim,
        "nli_label": nli_label,
        "nli_score": nli_score,
        "coverage": cov,
        "keywords": kws,
        "found_keywords": found,
        "final_score_0_1": fused,
        "marks_out_of_10": round(fused * 10, 2)
    }
    out["feedback"] = generate_feedback(model_answer, student_answer, out)
    out["feedback"]["big_o_result"] = big_o_result
    return out

# ---------------------------
# Quick CLI test
# ---------------------------
if __name__ == "__main__":
    print("\nQuick evaluator tests\n")

    model_quick = ("Quicksort is a divide-and-conquer sorting algorithm that selects a pivot, "
                   "partitions the array into elements less than and greater than the pivot, "
                   "and recursively sorts the partitions. The average time complexity is O(n log n).")

    # Case 1: correct complexity
    student1 = "Quicksort chooses a pivot, partitions the array, and recursively sorts partitions. Average time complexity is O(n log n)."
    out1 = evaluate_answer(model_quick, student1)
    print("Case 1 - correct complexity")
    print("Marks:", out1['marks_out_of_10'])
    print("Feedback messages:", out1['feedback']['messages'])
    print("Missed:", out1['feedback']['missed_points'])
    print("Incorrect:", out1['feedback']['incorrect_points'])
    print("big_o:", out1['feedback']['big_o'])
    print()

    # Case 2: missing complexity
    student2 = "Quicksort chooses a pivot, partitions the array, and recursively sorts partitions."
    out2 = evaluate_answer(model_quick, student2)
    print("Case 2 - missing complexity")
    print("Marks:", out2['marks_out_of_10'])
    print("Feedback messages:", out2['feedback']['messages'])
    print("Missed:", out2['feedback']['missed_points'])
    print("Incorrect:", out2['feedback']['incorrect_points'])
    print("big_o:", out2['feedback']['big_o'])
    print()

    # Case 3: incorrect complexity
    student3 = "Quicksort chooses a pivot and partitions; average time complexity is O(n)."
    out3 = evaluate_answer(model_quick, student3)
    print("Case 3 - incorrect complexity (should be penalized)")
    print("Marks:", out3['marks_out_of_10'])
    print("Feedback messages:", out3['feedback']['messages'])
    print("Missed:", out3['feedback']['missed_points'])
    print("Incorrect:", out3['feedback']['incorrect_points'])
    print("big_o:", out3['feedback']['big_o'])
    print()

    # Case 4: non-algorithm question (OOP) should not trigger Big-O detection
    model_oop = ("Object-Oriented Programming (OOP) is a programming paradigm based on the concept of objects, "
                 "which contain data and methods. It emphasizes principles like encapsulation, inheritance, polymorphism, and abstraction.")
    student_oop = ("Object-Oriented Programming (OOP) is a programming paradigm based on objects that contain data and methods. "
                   "It emphasizes encapsulation, inheritance, polymorphism, and abstraction to promote reusable code.")
    out4 = evaluate_answer(model_oop, student_oop)
    print("Case 4 - OOP (should NOT mention complexity)")
    print("Marks:", out4['marks_out_of_10'])
    print("Feedback messages:", out4['feedback']['messages'])
    print("Missed:", out4['feedback']['missed_points'])
    print("Incorrect:", out4['feedback']['incorrect_points'])
    print("big_o:", out4['feedback']['big_o'])
    print("\nDone.")
