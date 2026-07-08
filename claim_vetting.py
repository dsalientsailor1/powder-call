
# --- OpenAI API Setup ---

# --- OpenAI API Setup ---
from openai import OpenAI, AsyncOpenAI
import os

# Set your OpenAI API key (recommended: use environment variable)


OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY environment variable not set.")

client = OpenAI(api_key=OPENAI_API_KEY)
async_client = AsyncOpenAI(api_key=OPENAI_API_KEY)


async def async_invoke_openai_prompt(
    prompt, model="gpt-4o", temperature=1, max_tokens=10000, response_format=None
):
    """
    Sends a prompt to OpenAI's Chat API and returns the response.
    Args:
        prompt (str): The prompt to send.
        model (str): The OpenAI model to use.
        temperature (float): Sampling temperature.
        max_tokens (int): Maximum tokens in the response.
        response_format (dict|None): Optional, for structured output (e.g., {"type": "json_object"})
    Returns:
        str: The response from the model.
    """
    kwargs = dict(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        max_tokens=max_tokens
    )
    if response_format is not None:
        # Only supported on certain models (e.g., gpt-4-1106-preview, gpt-4o)
        kwargs["response_format"] = response_format
    print("Calling completions.create")
    response = await async_client.chat.completions.create(**kwargs)
    return response.choices[0].message.content.strip()



def invoke_openai_prompt(
    prompt, model="gpt-4o", temperature=1, max_tokens=10000, response_format=None
):
    """
    Sends a prompt to OpenAI's Chat API and returns the response.
    Args:
        prompt (str): The prompt to send.
        model (str): The OpenAI model to use.
        temperature (float): Sampling temperature.
        max_tokens (int): Maximum tokens in the response.
        response_format (dict|None): Optional, for structured output (e.g., {"type": "json_object"})
    Returns:
        str: The response from the model.
    """
    kwargs = dict(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        max_tokens=max_tokens
    )
    if response_format is not None:
        # Only supported on certain models (e.g., gpt-4-1106-preview, gpt-4o)
        kwargs["response_format"] = response_format
    response = client.chat.completions.create(**kwargs)
    return response.choices[0].message.content.strip()



def validate_claim(claim_data: dict):
    prompt = f"""
You are a claims vetting agent. You will be given a medical claim and a set of possible flags (issues) that can invalidate a claim.
Your job is to:
1. Decide if the claim is valid or invalid.
2. If invalid, list all the flags (by name) that apply.
3. Provide a short rationale for your decision.

Return your answer as a JSON object with the following fields:
  - status: "valid" or "invalid"
  - flags: a list of flag names (empty if valid)
  - rationale: a short explanation

Claim Data:
{claim_data}

**Medical Flags:**
Flag Name                | Description                                         | Risk   | Example Claim
Gender-Diagnosis Conflict| Diagnosis or procedure does not align with gender   | High   | Male with "C-Section" or "Pregnancy"
Age-Medical Mismatch     | Diagnosis/treatment inappropriate for age group     | High   | Newborn billed for hypertension drugs
Drug-Diagnosis Mismatch  | Drug does not relate to submitted diagnosis         | Medium | Anti-TB drug for a sore throat diagnosis
Unsupported Lab Test     | Lab test billed but no diagnosis to justify it      | Medium | Hepatitis B test without hepatitis concern
Incomplete Demographics  | Missing age, gender, or other key data              | Low    | Claim missing patient age
Specialty Conflict       | Physician billing outside their specialty scope     | Medium | X-ray billed for malaria
"""
    schema = {
        "type": "object",
        "properties": {
            "status": {
                "type": "string",
                "enum": ["valid", "invalid"],
                "description": "Whether the claim is valid or invalid."
            },
            "flags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of flag names if invalid, empty if valid."
            },
            "rationale": {
                "type": "string",
                "description": "Short explanation for the decision."
            }
        },
        "required": ["status", "flags", "rationale"]
    }
    import json
    response = invoke_openai_prompt(
        prompt,
        model="gpt-4o",
        temperature=1,
        max_tokens=1000,
        response_format={"type": "json_schema", "json_schema": {"name": "claim_validation", "schema": schema}}
    )
    try:
        result = json.loads(response)
        return {
            "status": result.get("status", "invalid"),
            "flags": result.get("flags", []),
            "rationale": result.get("rationale", "No rationale provided.")
        }
    except Exception:
        return {
            "status": "invalid",
            "flags": [],
            "rationale": f"Could not parse model response: {response}"
        }


