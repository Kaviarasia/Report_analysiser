def answer_question(context: str, question: str) -> str:
    # Very simple logic for now
    question = question.lower()
    if "hemoglobin" in question and "hemoglobin" in context.lower():
        for line in context.split("\n"):
            if "hemoglobin" in line.lower():
                return f"Hemoglobin info: {line.strip()}"
    elif "cholesterol" in question:
        for line in context.split("\n"):
            if "cholesterol" in line.lower():
                return f"Cholesterol info: {line.strip()}"
    return "Sorry, I couldn’t find the answer in the report."
