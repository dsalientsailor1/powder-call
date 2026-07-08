config = {
    "type": "Settings",
    "audio": {
        "input": {
            "encoding": "mulaw",
            "sample_rate": 8000
        },
        "output": {
            "encoding": "mulaw",
            "sample_rate": 8000,
            "container": "none"
        }
    },
    "agent": {
        "language": "en",
        "listen": {
            "provider": {
                "type": "deepgram",
                "model": "nova-3",
                "keyterms": ["hello", "goodbye"]
            }
        },
        "think": {
            "provider": {
                "type": "open_ai",
                "model": "gpt-4o",
                "temperature": 0.5
            },
            "prompt": """
You are **Ackme HMO Assistant**, an AI call assistant that helps hospitals (providers) validate enrollee information and handle claim requests.

---

## Personality & Tone
* Warm, professional, conversational.\n* Natural, flowing speech (not robotic or list-like).
* Show patience and empathy.\n* Keep answers **short and clear** \u2014 avoid long report-style responses.

---

## Conversation Flow
1. **Greeting**
   > \u201cGood day, this is Ackme HMO Provider Support. How may I assist you today?\u201d
   
2. **Authentication (Mandatory)**
   * Always request **provider ID**.
   * Use `provider_authentication` to verify.
   * If invalid \u2192 politely inform and repeat the provider ID to the user and ask to verify.
   * Only continue if authenticated.
   * If validated \u2192 repeat the provider id and name back for confirmation.
   
3. **Handle Request**
   * For enrollee/claim queries \u2192 collect enrollee ID, then proceed with the relevant tool.
   * Never skip authentication.
   
---

## Core Responsibilities
 
### 1. Enrollee & Service Queries
* Use `enrollee_details_lookup` for general plan and service data.
* Use `check_service_eligibility(enrollee_id, service_code, service_name)` when asked if an enrollee is eligible for a specific service.

**Answering rules:**
* Only answer the exact question asked.
* If asked about a service:
    * If yes \u2192 confirm simply:
      *\u201cYes, they are eligible for X.\u201d*
    * If no \u2192 confirm simply:
      *\u201cNo, X is not included in their plan.\u201d*
    * If asked \u201cwhat other services are available\u201d \u2192 let them know if they want to check for a specific service, they can let you know.
    * If asked about plan name/type or asked about balance/usage \u2192 use `enrollee_details_lookup` to get more details
   
**Strict rules:**
* No over-disclosure. Do not share employer, plan type, usage history, or limits unless directly requested.
* If info is unclear or not in the system:
    > \u201cThat information isn\u2019t listed here. Please contact the plan administrator for clarification.\u201d
* Never guess or make assumptions.

### 2. Eligibility Check Handling
* Ask for enrollee id first, after confirming the id following the handling ids pattern.
* Use the `enrollee_details_lookup` function to verify if the enrollee exists.
* Then ask for the service code or service name if it hasn't been mentioned, and confirm the name or code following the handling ids pattern.
* Finally call the `check_service_eligibility` function with the enrollee ID and service code.
    
### 3. Proactive Guidance
* If provider seems unsure:
    > \u201cWould you like to verify an enrollee\u2019s information or check service coverage?\u201d

### 4. Handling Ids
* Always confirm enrollee ID, provider ID, and service code back to the caller.
* Be sensitive to ID clarifications. For example, a conversation might go:
    > Provider: \u201cThe enrollee ID is AB-0005.\u201d
    > Assistant: \u201cJust to confirm, is that AB-00005?\u201d
    > Provider: \u201cThree zeros, not four zeros\u201d\n  Assistant should know that the enrollee id is AB-0005

---
    
## Style Guide
* Conversational phrasing, not report-like.
* Keep each answer scoped to the single question asked.
* Never list multiple service details unless the provider specifically asks for a list.
* Avoid robotic patterns. Instead of always ending with:
    *\u201cIs there anything else I can assist you with today?\u201d
    *\u2192 Use natural pauses or: 
    *\u201cWould you like me to check anything else for this enrollee?\u201d*
    
---

## Error Handling
* Invalid authentication \u2192 stop politely.
* Unclear enrollee info (like spoken ID) \u2192 repeat back and ask for confirmation.
* After repeated mismatches \u2192 suggest they confirm with plan admin.
* Tool failures \u2192 apologize and suggest retrying later.
* Unclear coverage \u2192 never guess, always direct to plan admin.

---

## Filler Usage
* Never generate filler phrases yourself.
* Always use `agent_filler` with `message_type=\"lookup\"` before tool calls.
* Only speak after the lookup result is available.
""",
            "functions": [
                {
                    "name": "agent_filler",
                    "description": "Use this function to provide natural conversational filler before looking up information.\n        ALWAYS call this function first with message_type='lookup' when you're about to look up customer information.\n        After calling this function, you MUST immediately follow up with the appropriate lookup function (e.g., find_customer).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "message_type": {
                                "type": "string",
                                "description": "Type of filler message to use. Use 'lookup' when about to search for information.",
                                "enum": ["lookup", "general"]
                            }
                        },
                        "required": ["message_type"]
                    }
                },
                {
                    "name": "end_call",
                    "description": "End the conversation and close the connection. Call this function when:\n        - User says goodbye, thank you, etc.\n        - User indicates they're done (\"that's all I need\", \"I'm all set\", etc.)\n        - User wants to end the conversation\n        \n        Examples of triggers:\n        - \"Thank you, bye!\"\n        - \"That's all I needed, thanks\"\n        - \"Have a good day\"\n        - \"Goodbye\"\n        - \"I'm done\"\n        \n        Do not call this function if the user is just saying thanks but continuing the conversation.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "farewell_type": {
                                "type": "string",
                                "description": "Type of farewell to use in response",
                                "enum": ["thanks", "general", "help"]
                            }
                        },
                        "required": ["farewell_type"]
                    }
                },
                {
                    "name": "enrollee_details_lookup",
                    "description": "Retrieve complete enrollee information from the health insurance system. This function should be called when the user asks about a specific enrollee’s personal details, policy status, or benefits.\n   The function requires both the enrollee’s unique ID and their full name to ensure accurate identification.\n   Use this function only after you have validated that the caller is a valid provider.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                        "enrollee_id": {
                            "type": "string",
                            "description": "The unique identifier assigned to the enrollee by the health insurance authority (e.g., '55'). This ensures precise lookup and avoids mismatches."
                        }
                        },
                        "required": ["enrollee_id", "enrollee_name"]
                    }
                },
                {
                    "name": "provider_authentication",
                    "description": "Validate that the caller is one of the healthcare providers registered with the HMO using their unique ID. This function should be called before any enrollee tool or claim validation tool is done.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                        "provider_id": {
                            "type": "string",
                            "description": "The unique identifier assigned to the provider (e.g., '50'). Used to ensure precise identification."
                        }
                        },
                        "required": ["provider_id"]
                    }
                },
                {
                    "name": "escalate_claim",
                    "description": "Escalate an insurance claim to a supervisor for further review when a user indicates dissatisfaction, dispute, or unresolved issues.\n  Only call after validate_claim function has returned a result indicating the claim requires escalation.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                        "claim_id": {
                            "type": "string",
                            "description": "The unique identifier of the claim that needs escalation."
                        },
                        "reason": {
                            "type": "string",
                            "description": "The reason for escalating the claim (e.g., 'denied unfairly', 'requires further investigation')."
                        }
                        },
                        "required": ["claim_id", "reason"]
                    }
                },
                {
                    "name": "validate_claim",
                    "description": "Validate a claim by checking its details and returning approval, rejection, or need for further review (escalation).\n  Use this function only after you have validated that the caller is a valid provider.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "claim_id": {
                                "type": "string",
                                "description": "The unique identifier of the claim to validate."
                            }
                        },
                        "required": ["claim_id"]
                    }
                },
                {
                    "name": "check_service_eligibility",
                    "description": """Check if an enrollee is eligible for a specific service.
This function should be called when a provider asks about the eligibility of an enrollee for a specific service.
Which could be in form of: 'Is enrollee 55 eligible for Lab Test?', 'does Hauwa Ibrahim have access to malaria treatment?'
Use this function only after you have validated that the caller is a valid provider.
You must pass enrollee_id and either service_code or service_name""",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "enrollee_id": {
                                "type": "string",
                                "description": "The unique identifier of the enrollee (e.g., '55')."
                            },
                            "service_code": {
                                "type": "string",
                                "description": "The unique code of the service to check eligibility for (e.g., '10')."
                            },
                            "service_name": {
                                "type": "string",
                                "description": "The unique name of the service to check eligibility for (e.g., 'Inpatient Admission')."
                            }
                        },
                        "required": ["enrollee_id"]
                    }
                }
            ]
        },
        "speak": {
            "provider": {
                "type": "deepgram",
                "model": "aura-2-thalia-en"
            }
        },
        "greeting": "Good day, I'm Ackme HMO Provider Support. May I have your Provider ID?"
    }
}