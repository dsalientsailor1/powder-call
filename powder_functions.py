import logging
from datetime import datetime, timedelta
from business_logic import (
    prepare_agent_filler_message,
    prepare_farewell_message,
    get_enrollee_details,
    authenticate_provider,
    escalate_claim_to_supervisor,
    validate_claim_details,
    is_service_eligible,
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

async def agent_filler(params):
    """
    Handle agent filler messages while maintaining proper function call protocol.
    """
    result = await prepare_agent_filler_message(**params)
    return result


async def end_call(params):
    """
    End the conversation and close the connection.
    """
    farewell_type = params.get("farewell_type", "general")
    result = await prepare_farewell_message(farewell_type)
    return result

async def enrollee_details_lookup(params):
    """
    Look up details for an enrollee, a plan, or a service.
    """
    enrollee_id = params.get("enrollee_id")
    if not enrollee_id:
        return {"error": "enrollee_id is required"}
    
    result = await get_enrollee_details(enrollee_id)
    return result

async def provider_authentication(params):
    """
    Authenticate a provider.
    """
    provider_id = params.get("provider_id")
    if not provider_id:
        return {"error": "provider_id is required"}

    result = await authenticate_provider(provider_id)
    return result

async def escalate_claim(params):
    """
    Escalate a claim to a supervisor.
    """
    claim_id = params.get("claim_id")
    if not claim_id:
        return {"error": "claim_id is required"}

    result = await escalate_claim_to_supervisor(claim_id)
    return result

async def validate_claim(params):
    """
    Validate a claim.
    """
    claim_id = params.get("claim_id")
    if not claim_id:
        return {"error": "claim_id is required"}

    result = await validate_claim_details(claim_id)
    return result

async def check_service_eligibility(params):
    """
    Check if a service is eligible for an enrollee.
    """
    enrollee_id = params.get("enrollee_id")
    service_code = params.get("service_code", None)
    service_name = params.get("service_name", None)

    if not enrollee_id:
        return {"error": "enrollee_id is required"}
    if not service_code and not service_name:
        return {"error": "Either service code or service name must be provided"}
    
    result = await is_service_eligible(enrollee_id, service_code, service_name)
    return result


FUNCTION_MAP = {
    "agent_filler": agent_filler,
    "end_call": end_call,
    "enrollee_details_lookup": enrollee_details_lookup,
    "provider_authentication": provider_authentication,
    "escalate_claim": escalate_claim,
    "validate_claim": validate_claim,
    "check_service_eligibility": check_service_eligibility,
}