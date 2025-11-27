import os
from dotenv import load_dotenv
import sqlite3
import bcrypt
import asyncio
from google import genai
from google.genai.errors import APIError
from test_gemini_v2 import LLM_Agent

load_dotenv() # Load environment variables from .env file

from google.adk.agents import Agent, SequentialAgent, ParallelAgent, LoopAgent
from google.adk.apps.app import App, EventsCompactionConfig
from google.adk.models.google_llm import Gemini
from google.adk.runners import InMemoryRunner, Runner
from google.adk.tools import AgentTool, FunctionTool, google_search
from google.adk.sessions import InMemorySessionService
from google.genai import types

APP_NAME = "doctor_app_compacting"
USER_ID = "test_user"

session_service = InMemorySessionService()

print("✅ ADK components imported successfully.")

retry_config=types.HttpRetryOptions(
    attempts=5,  # Maximum retry attempts
    exp_base=7,  # Delay multiplier
    initial_delay=1,
    http_status_codes=[429, 500, 503, 504], # Retry on these HTTP errors
)

print("✅ Retry configuration set successfully.")

#Set the model to use.
model_to_use = "gemini-2.5-flash"
#Create a Doctor Agent tool with connection to the database for authentication.
doctor_agent_db_tool = LLM_Agent(
            agent_name="DoctorAgent",
            password="doctorpass", 
            model_name=model_to_use,
            instruction="You are a medical assistant. Only discuss health-related topics."
        )

#Create a Grocery Agent tool with connection to the database for authentication.
grocery_agent_db_tool = LLM_Agent(
            agent_name="GroceryAgent",
            password="grocerypass", 
            model_name=model_to_use,
            instruction="You are a grocery assistant. Only discuss grocery-related topics."
        )

def doctor_db_tool(request_type: str = "read", 
                    field: str = None, 
                    value: str = None, 
                    customer_id: int = None):
    """
    Tool to access the doctor database.
    
    Args:
        request_type: 'read' or 'write'.
        field: The field to read or write (e.g., 'name', 'medical_remarks').
        value: The value to write (only for 'write' requests).
        customer_id: The ID of the customer.
    """
    return doctor_agent_db_tool.run_data_request(request_type, field=field, value=value, customer_id=customer_id)

def grocery_db_tool(request_type: str, 
                    field: str = None, 
                    value: str = None, 
                    customer_id: int = None):
    """
    Tool to access the grocery database.
    
    Args:
        request_type: 'read' or 'write'.
        field: The field to read or write (e.g., 'name', 'grocery_remarks').
        value: The value to write (only for 'write' requests).
        customer_id: The ID of the customer.
    """
    return grocery_agent_db_tool.run_data_request(request_type, field=field, value=value, customer_id=customer_id)

# Doctor Agent: Its job is to use the doctor_agent_db_tool to present findings.
doctor_agent = Agent(
    name="DoctorAgent",
    model=Gemini(
        model=model_to_use,
        retry_options=retry_config
    ),
    instruction= ("You are a medical assistant. "
        "Use google_search for general medical knowledge, "
        "and doctor_db_tool to read/write patient data in the database."),
    tools=[google_search, FunctionTool(doctor_db_tool), FunctionTool(grocery_db_tool)],
    output_key="doctor_findings",  # The result of this agent will be stored in the session state with this key.
)

print("✅ doctor_agent created.")

# Grocery Agent: Its job is to use the grocery_agent_db_tool to present findings.
grocery_agent = Agent(
    name="GroceryAgent",
    model=Gemini(
        model=model_to_use,
        retry_options=retry_config
        ),
    instruction=("You are a specialized grocery assistant. "
        "Your only job is to use the google_search tool and the grocery_db_tool to present findings."),
    tools=[google_search, grocery_db_tool],
    output_key="grocery_findings",  # The result of this agent will be stored in the session state with this key.
)

print("✅ grocery_agent created.")

app = App(
        name=APP_NAME,
        root_agent=doctor_agent,
    )

# Re-define our app with Events Compaction enabled
async def main():
    # 1) Create or reuse a session
    session_id = "test-db-session-02"
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=session_id,
    )
    
    # 3) Create Runner:
    #    - pass the App object via `app=...`
    #    - do NOT pass `agent=` when app is provided
    runner = Runner(
        app=app,
        session_service=session_service,
    )

    # 4) Build user message
    user_msg = types.Content(
        role="user",
        parts=[types.Part(text="Hello! My name is Alice. What is my phone number?")],
    )

    # 5) Run one turn
    final_text = None
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session_id,
        new_message=user_msg,
    ):
        if event.is_final_response() and event.content and event.content.parts:
            final_text = event.content.parts[0].text

    print("Doctor Findings:", final_text)

if __name__ == "__main__":
    asyncio.run(main())
