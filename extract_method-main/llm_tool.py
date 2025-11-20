from openai import OpenAI

client = OpenAI(
  api_key="PASTE_YOUR_OPENAI_API_KEY_HERE"
)

import os
import sys
import json

def process_json(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"Error: File not found at {file_path}")
        sys.exit(1)
    except json.JSONDecodeError:
        print(f"Error: Could not decode JSON from {file_path}")
        sys.exit(1)
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        sys.exit(1)

    primary_info = {
        "method_name": data.get("method_name"),
        "class_name": data.get("class_name"),
        "destination_class": data.get("destination_class")
    }

    extract_refactoring_data = {
        "extractable_nodes": data.get("extractable_nodes_numbers"),
        "extractable_snippets": data.get("extractable_code_snippets"),
        "input_vars": data.get("input_variable_names"),
        "output_vars": data.get("output_variable_names"),
        "original_code": data.get("original_method_code")
    }
    return primary_info, extract_refactoring_data



if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Usage: python {sys.argv[0]} <path_to_json_file>")
        sys.exit(1)
    
    json_file_path = sys.argv[1]
    primary_info, extract_refactoring_data = process_json(json_file_path)

    prompt ="""Apply this prompt to the attached JSON file.
    I'm providing you with a JSON file that contains information extracted from a Java method, including the full original method code, the list of extractable nodes, input variables, and output variables. Your task is to simulate Extract Method Refactoring:

    1. Read the JSON data and identify which part of the original method corresponds to the `extractable_code_snippets`.
    2. Create a new private helper method that contains that extracted logic.
    3. Update the original method by replacing the extracted section with a single call to this new method.
    4. Before calling the new method, insert a short explanatory comment describing what the extracted method does
    5. The new method's parameters must include all variables listed in `input_variable_names` and return any values listed in `output_variable_names` (if any).
    6. Give the new method a short, meaningful name that describes its purpose based on the extracted logic.
    7. Return your result in plain Java code, not JSON, containing:
    - The refactored original method
    - The newly extracted method

    Make sure to:
    - Preserve indentation and formatting style similar to the original method.
    - Keep the method structure readable and consistent with typical Java conventions.
    - Avoid adding extra explanations or comments — only return clean Java code as output.

    IMPORTANT OUTPUT FORMAT OVERRIDE:
    Return ONLY a single JSON object with these exact keys:
    - "extract_method_name": string
    - "updated_original_method": string (Java code of the refactored original method)
    - "extracted_method": string (Java code of the newly extracted method)

    Rules:
    - Output ONLY the JSON object. No markdown, no explanations.
    - Keep all line breaks inside the JSON string values.
    """
    
    messages = [
        {"role": "system", "content": "You are a Java refactoring assistant."},
        {"role": "user", "content": prompt},
        {"role": "user", "content": json.dumps(extract_refactoring_data, ensure_ascii=False)}
    ]

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=messages
    )

    content = response.choices[0].message.content.strip()

    try:
        result = json.loads(content)
    except json.JSONDecodeError:
        start = content.find("{")
        end = content.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                result = json.loads(content[start:end+1])
            except Exception:
                print("❌ Model output is not valid JSON:\n", content)
                sys.exit(1)
        else:
            print("❌ Model output is not valid JSON:\n", content)
            sys.exit(1)

    required_keys = ["extract_method_name", "updated_original_method", "extracted_method"]
    for k in required_keys:
        if k not in result or not isinstance(result[k], str):
            print(f"❌ Missing or invalid '{k}' in model output.")
            sys.exit(1)

    
    base = os.path.splitext(os.path.basename(json_file_path))[0]


    result_dir = os.path.join(os.path.dirname(json_file_path), "Final Refactor Result")
    os.makedirs(result_dir, exist_ok=True)


    filename_base = f"{base}_refactor_result"

    summary = {
        "method_name": primary_info.get("method_name"),
        "class_name": primary_info.get("class_name"),
        "destination_class": primary_info.get("destination_class"),
        "extract_method_name": result.get("extract_method_name"),
    }
    json_path = os.path.join(result_dir, f"{filename_base}.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    java_code = result["updated_original_method"].rstrip() + "\n\n" + result["extracted_method"].rstrip() + "\n"
    java_path = os.path.join(result_dir, f"{filename_base}.java")
    with open(java_path, "w", encoding="utf-8") as f:
        f.write(java_code)

    print("✅ Saved JSON:", json_path)
    print("✅ Saved Java:", java_path)
    print("🔹 Extract method name:", result["extract_method_name"])
    print("🔹 Destination Class:", primary_info["destination_class"])

