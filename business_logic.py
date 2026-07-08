import os
import json
import asyncio
import requests
from dotenv import load_dotenv

from claim_vetting import async_invoke_openai_prompt

load_dotenv()

DEV = os.getenv("DEV", True)
VALIDATE_CLAIM_URL = os.getenv("VALIDATE_CLAIM_URL", None)
ENROLLEE_DETAILS_URL = os.getenv("ENROLLEE_DETAILS_URL", None)
PROVIDER_URL = os.getenv("PROVIDER_URL", None)
ESCALATE_CLAIM_URL = os.getenv("ESCALATE_CLAIM_URL", None)

def is_prod_ready():
    if not DEV:
        if not ENROLLEE_DETAILS_URL:
            return False
        if not VALIDATE_CLAIM_URL:
            return False
        if not PROVIDER_URL:
            return False
        if not ESCALATE_CLAIM_URL:
            return False
    
    return True



async def prepare_agent_filler_message(message_type):
    """
    Handle agent filler messages while maintaining proper function call protocol.
    Returns a simple confirmation first, then sends the actual message to the client.
    """
    # First prepare the result that will be the function call response
    result = {"status": "queued", "message_type": message_type}

    # Prepare the inject message but don't send it yet
    if message_type == "lookup":
        inject_message = {
            "type": "InjectAgentMessage",
            "message": "Let me look that up for you...",
        }
    else:
        inject_message = {
            "type": "InjectAgentMessage",
            "message": "One moment please...",
        }

    # Return the result first - this becomes the function call response
    # The caller can then send the inject message after handling the function response
    return {"function_response": result, "inject_message": inject_message}


async def prepare_farewell_message(farewell_type):
    """End the conversation with an appropriate farewell message and close the connection."""
    # Prepare farewell message based on type
    if farewell_type == "thanks":
        message = "Thank you for calling! Have a great day!"
    elif farewell_type == "help":
        message = "I'm glad I could help! Have a wonderful day!"
    else:  # general
        message = "Goodbye! Have a nice day!"

    # Prepare messages but don't send them
    inject_message = {"type": "InjectAgentMessage", "message": message}

    close_message = {"type": "close"}

    # Return both messages to be sent in correct order by the caller
    return {
        "function_response": {"status": "closing", "message": message},
        "inject_message": inject_message,
        "close_message": close_message,
    }


async def get_enrollee_details(enrollee_id):
    """
    Get details for a specific enrollee.
    """
    if DEV:
        enrollees = [
            {
                "enrollee": {
                    "id": "88",
                    "name": "Hauwa Ibrahim",
                    "dob": "1988-06-14",
                    "scheme": "Corporate Scheme - ABC Ltd",
                    "plan": {
                        "plan_code": "PEARL",
                        "plan_name": "Pearl Plan",
                        "status": "Inactive",
                        "annual_coverage_limit": 1100000,
                        "annual_coverage_used": 15000
                    },
                    "is_dependent": False
                },
                "service_limits": [
                    {
                        "service_code": "18",
                        "category": "Inpatient Admission",
                        "annual_cap": 200000,
                        "tariff_amount": 20000
                    },
                    {
                        "service_code": "32",
                        "category": "Laboratory",
                        "annual_cap": None,
                        "tariff_amount": 15000
                    }
                ],
                "utilization_history": [
                    {
                        "service_code": "18",
                        "category": "Inpatient Admission",
                        "amount_used": 15000,
                        "last_service_date": "2025-04-20"
                    }
                ]
            },
            {
                "enrollee": {
                    "id": "65",
                    "name": "David Mark",
                    "dob": "1988-06-14",
                    "scheme": "Corporate Scheme - ABC Ltd",
                    "plan": {
                        "plan_code": "PEARL",
                        "plan_name": "Pearl Plan",
                        "status": "Active",
                        "annual_coverage_limit": 1100000,
                        "annual_coverage_used": 450000
                    },
                    "is_dependent": False
                },
                "service_limits": [
                    {
                        "service_code": "18",
                        "category": "Inpatient Admission",
                        "annual_cap": 200000,
                        "tariff_amount": 20000
                    },
                    {
                        "service_code": "32",
                        "category": "Laboratory",
                        "annual_cap": None,
                        "tariff_amount": 15000
                    }
                ],
                "utilization_history": [
                    {
                        "service_code": "18",
                        "category": "Inpatient Admission",
                        "amount_used": 15000,
                        "last_service_date": "2025-04-20"
                    },
                    {
                        "service_code": "32",
                        "category": "Full Blood Count (FBC)",
                        "amount_used": 1085000,
                        "last_service_date": "2025-04-20"
                    }
                ]
            }
        ]
        enrollee = [i for i in enrollees if i["enrollee"]["id"].lower() == enrollee_id.lower()]

        if enrollee:
            return {"status": "success", "data": enrollee[0]}
        return {"error": "Enrollee not found"}
    else:
        is_prod_ready()
        response = requests.get(ENROLLEE_DETAILS_URL, params={"enrollee_id": enrollee_id})
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": "Unable to retrieve enrollee"}


async def authenticate_provider(provider_id):
    """
    Authenticate a provider.
    """
    if DEV:
        providers = [
            {
                "id": "19",
                "name": "John Smith Medical Center",
            },
            {
                "id": "52",
                "name": "Trust Charitos Hospital",
            },
            {
                "id": "33",
                "name": "General Hospital",
            }
        ]
        provider = [i for i in providers if i["id"].lower() == provider_id.lower()]

        if provider:
            return {"status": "success", "data": provider[0]}
        return {"error": "Provider not found"}
    else:
        is_prod_ready()
        response = requests.get(PROVIDER_URL, params={"provider_id": provider_id})
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": "Unable to authenticate provider. Technical issue"}


async def escalate_claim_to_supervisor(claim_id, reason):
    """
    Escalate a claim to a supervisor for further review.
    """
    if DEV:
        # Simulate the escalation process
        await asyncio.sleep(1)  # Simulate some processing time

        return {"status": "escalated", "claim_id": claim_id, "reason": reason}
    else:
        is_prod_ready()
        data = {"claim_id": claim_id, "reason": reason}
        response = requests.post(ESCALATE_CLAIM_URL, data=data)
        if response.status_code == 200:
            return {"status": "escalated", "claim_id": claim_id, "reason": reason}
        else:
            return {"error": "unable to escalate claim"}


async def validate_claim_details(claim_id):
    """
    Validate the details of a claim.
    """
    if DEV:
        # Simulate the validation process
        await asyncio.sleep(1)  # Simulate some processing time

        options = [
            {"status": "error", "message": "Claim couldn't be found"},
            {"status": "success", "message": "Claim is approved"},
            {"status": "success", "message": "Claim needs further review by a medical personnel"},
            {"status": "success", "message": "Claim has been rejected."}
        ]

        import random
        return random.choice(options)
    else:
        is_prod_ready()
        response = requests.get(VALIDATE_CLAIM_URL, params={"claim_id": claim_id})
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": "Couldn't validate claim"}


async def is_service_eligible(enrollee_id, service_code: str = None, service_name: str = None):
    """
    Check if a service is eligible for an enrollee.
    """
    enrollee_details = await get_enrollee_details(enrollee_id)
    if not enrollee_details or "error" in enrollee_details:
        return {"error": f"Enrollee not found. Can you confirm the enrollee ID is {enrollee_id}?"}
    
    enrollee_details = enrollee_details["data"]

    print(f"Enrollee Details: {enrollee_details}")

    if enrollee_details["enrollee"]["plan"]["status"] != "Active":
        return {"error": "Enrollee doesn't have an active premium"}
    
    print(f"enrollee services: {enrollee_details.get("service_limits", "No service limits key")}")
    print(f"Enrollee details keys: {enrollee_details.keys()}")

    if not service_code and not service_name:
        return {"error": "Either service name or service code must be provided."}

    if service_code:
        service = [i for i in enrollee_details["service_limits"] if i["service_code"] == service_code]
        if not service:
            return {"error": f"Service with code {service_code} not found for enrollee {enrollee_id}"}
        
    if service_name:
        service = [i for i in enrollee_details["service_limits"] if i["category"].lower() == service_name.lower()]
        if not service:
            return {"error": f"Service with code {service_code} not found for enrollee {enrollee_id}"}
    
    service_amount = service[0]["tariff_amount"]
    service_annual_cap = service[0]["annual_cap"]
    service_utilization = [i for i in enrollee_details["utilization_history"] if i["service_code"] == service_code]
    service_amount_used = service_utilization[0]["amount_used"] if service_utilization else 0
    
    plan = enrollee_details["enrollee"]["plan"]
    plan_annual_cap = plan["annual_coverage_limit"]
    plan_amount_used = plan["annual_coverage_used"]

    if service_annual_cap is not None:
        remaining_balance = service_annual_cap - service_amount_used
        if service_amount > remaining_balance:
            return {"error": f"{service[0]['category']} service amount which is {service_amount} exceeds the remaining balance {remaining_balance} of {enrollee_details['enrollee']['name']}'s {service[0]['category']} service"}
    if service_amount > plan_annual_cap - plan_amount_used:
        return {"error": f"{service[0]['category']} service amount which is {service_amount} exceeds the remaining balance {plan_annual_cap - plan_amount_used} of {enrollee_details['enrollee']['name']}'s {plan['plan_name']} plan"}

    return {"status": "eligible", "service_code": service_code, "service_amount": service_amount}


async def conversation_class(scenario, scoring, status, remark):
    """
    Classify a conversation
    """
    print(f"Scenario: {scenario}, Scoring: {scoring}, Status: {status}, Remark: {remark}")



CLASSIFICATION_PROMPT = """
                        Scenario                       | Scoring |      Status        | Remarks

Straightforward Approval (accommodation within limit)  |  High   |      Approved      | Clear match to coverage, enrollee active, within limit, tariff available

Partial Approval (dental over cap)                     | Medium  | Approved (Partial) | Service covered but over sub-limit; approved partial amount, balance out-of-pocket

Non-Covered Service (spa)                              |   Low   |      Denied        | Service not in plan coverage list

Unclear/Incomplete Case (needs more info)              | Medium  |     Escalated      | Missing service details or cost breakdown; requires human Processing Center input

Outright Rejection (cancer care excluded)              |   Low   |       Denied       | Explicit plan exclusion with no waiver provision

Noisy/Rowdy Call (unable to retrieve enrollee info)    |   Low   |       Denied       | Poor audio after retries; AI drops call and logs reason

Use the conversation transcript provided to select the single best row from the table.
Respond only in JSON with the keys scenario, scoring, status, and remark.

Transcript:
{transcript}
"""

CLASSIFICATION_SCHEMA = {
    "type": "object",
    "properties": {
        "scenario": {"type": "string"},
        "scoring": {"type": "string"},
        "status": {"type": "string"},
        "remark": {"type": "string"},
    },
    "required": ["scenario", "scoring", "status", "remark"],
}


async def classify_conversation_transcript(transcript: str) -> dict:
    """Calls the LLM to classify the entire conversation transcript."""
    print("INSIDE FUNCTION======")
    if not transcript or not transcript.strip():
        return {
            "scenario": "Unclear/Incomplete Case (needs more info)",
            "scoring": "Medium",
            "status": "Escalated",
            "remark": "No transcript available for classification",
        }

    prompt = CLASSIFICATION_PROMPT.format(transcript=transcript.strip())
    try:
        print("Invoke function")
        response = await async_invoke_openai_prompt(
            prompt,
            response_format={"type": "json_schema", "json_schema": {"name": "conversation_class", "schema": CLASSIFICATION_SCHEMA}},
        )
        print(f"Invocation done: {response}")
        data = json.loads(response)
        print(f"Json Loading done: {data}")
        return {
            "scenario": data.get("scenario", ""),
            "scoring": data.get("scoring", ""),
            "status": data.get("status", ""),
            "remark": data.get("remark", ""),
        }
    except Exception as exc:
        return {
            "scenario": "Unclear/Incomplete Case (needs more info)",
            "scoring": "Medium",
            "status": "Escalated",
            "remark": f"Classification failed: {exc}",
        }
