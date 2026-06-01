# quick_test.py
from evaluator import evaluate_answer

model = ("Quicksort is a divide-and-conquer sorting algorithm that selects a pivot, "
         "partitions the array into elements less than and greater than the pivot, "
         "and recursively sorts the partitions. Average time complexity is O(n log n).")

answers = [
    "Quicksort is a divide and conquer sorting algorithm that chooses a pivot, partitions elements, and recursively sorts them. Its average time complexity is O(n log n).",
    "Quicksort divides an array by pivot but average complexity is O(n^2).",
    "Sorts array using recursion only.",
    "hello"
]

for a in answers:
    out = evaluate_answer(model, a)
    print("Answer:", a)
    print("Similarity:", round(out['similarity'],3))
    print("NLI:", out['nli_label'], round(out['nli_score'],3))
    print("Coverage:", round(out['coverage'],3))
    print("Keywords:", out['keywords'])
    print("Found:", out['found_keywords'])
    print("Marks (out of 10):", round(out['marks_out_of_10'],2))
    print("-"*60)
