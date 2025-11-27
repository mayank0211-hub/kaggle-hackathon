import sqlite3
import bcrypt
import os
import asyncio
from google import genai
from google.genai.errors import APIError
from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.runners import InMemoryRunner, Runner
load_dotenv()

# --- Setup and Constants ---
DATABASE_NAME = os.getenv('DATABASE_NAME')
# IMPORTANT: Replace 'YOUR_GEMINI_API_KEY' with your actual key or ensure
# the GEMINI_API_KEY environment variable is set.
# The 'genai.Client()' will automatically use the environment variable.

# --- NOTE: For this demonstration, I've kept the explicit key set, 
# --- but in a real app, use environment variables for security.
os.environ['GEMINI_API_KEY'] = os.getenv('GEMINI_API_KEY')

if 'GEMINI_API_KEY' not in os.environ:
    print("Warning: GEMINI_API_KEY environment variable not found. LLM calls will fail.")

# Placeholder for retry configuration
retry_config = None 

# --- Database Initialization (Run this once) ---
def get_db_connection():
    """Returns a connection object to the database."""
    return sqlite3.connect(DATABASE_NAME)

def init_db():
    # ... (Database initialization code remains the same)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agents (
            agent_name TEXT PRIMARY KEY,
            role TEXT NOT NULL,
            password_hash TEXT NOT NULL
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS permissions (
            role TEXT NOT NULL,
            field_name TEXT NOT NULL,
            can_read INTEGER NOT NULL,
            can_write INTEGER NOT NULL,
            PRIMARY KEY (role, field_name)
        );
    """)
    doctor_pass_hash = bcrypt.hashpw("doctorpass".encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    grocery_pass_hash = bcrypt.hashpw("grocerypass".encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    agents_data = [
        ("DoctorAgent", "doctor", doctor_pass_hash),
        ("GroceryAgent", "grocery", grocery_pass_hash),
    ]
    cursor.executemany("INSERT OR IGNORE INTO agents VALUES (?, ?, ?)", agents_data)
    permissions_data = [
        ("doctor", "name", 1, 0), ("doctor", "address", 1, 0), ("doctor", "phone_nr", 1, 0), ("doctor", "medical_remarks", 1, 1),
        ("grocery", "name", 1, 0), ("grocery", "address", 1, 0), ("grocery", "phone_nr", 0, 0), ("grocery", "grocery_remarks", 1, 1),
    ]
    cursor.executemany("INSERT OR IGNORE INTO permissions VALUES (?, ?, ?, ?)", permissions_data)
    conn.commit()
    conn.close()
    print(f"Database '{DATABASE_NAME}' initialized with agents and permissions.")

# --- Database and Authentication Functions (Remain the same) ---

def authenticate_agent(agent_name, password):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash FROM agents WHERE agent_name=?", (agent_name,))
    row = cursor.fetchone()
    conn.close()
    if row:
        stored_hash = row[0]
        return bcrypt.checkpw(password.encode('utf-8'), stored_hash.encode('utf-8'))
    return False

def get_role_permissions(role):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT field_name, can_read, can_write FROM permissions WHERE role=?", (role,))
    perms = {
        field: {'read': bool(can_read), 'write': bool(can_write)} 
        for field, can_read, can_write in cursor.fetchall()
    }
    conn.close()
    return perms

def agent_can(agent_role, field, action):
    permissions = get_role_permissions(agent_role)
    return permissions.get(field, {}).get(action, False)


# --- Generic Authenticated Agent Class ---
class LLM_Agent:
    def __init__(self, agent_name, password, model_name, instruction):
        if not authenticate_agent(agent_name, password):
            raise PermissionError(f"Authentication failed for agent: {agent_name}")
            
        self.agent_name = agent_name
        self.conn = get_db_connection()

        cursor = self.conn.cursor()
        cursor.execute("SELECT role FROM agents WHERE agent_name=?", (self.agent_name,))
        role_result = cursor.fetchone()
        if not role_result:
             raise ValueError(f"Role not found for agent: {agent_name}")
        self.role = role_result[0]

        self.client = genai.Client()
        self.model_name = model_name
        self.system_instruction = instruction
        print(f"Agent '{agent_name}' ({self.role}) initialized successfully.")

    def can_access_field(self, field, action='read'):
        return agent_can(self.role, field, action)

    async def run_llm_task(self, prompt: str):
        print(f"--- {self.agent_name} running LLM task ---")
        try:
            agent = Agent(
                name=self.agent_name,
                role=self.role,
                model=self.model_name,
                system_instruction=self.system_instruction,
            )
            runner = InMemoryRunner(agent=agent)
            response = await runner.run(prompt)
            return response.text
        except APIError as e:
            return f"LLM API Error: {e}. Check your API Key and model name."
        except Exception as e:
            return f"An unexpected error occurred during LLM call: {e}"


    async def run_data_request(self, request_type, **kwargs):
        """Example request processing with permission checks."""
        if request_type == 'read':
            field = kwargs.get('field')
            customer_id = kwargs.get('customer_id')
            
            if not all([field, customer_id]):
                 return "Error: 'field' or 'customer_id' parameter missing for read request."
            
            if not self.can_access_field(field, 'read'):
                return f"Access denied for '{self.agent_name}' to read field: **{field}**"
            
            print(f"ACCESS GRANTED: Reading {field} for customer {customer_id}...")
            
            # 1. FETCH THE ACTUAL DATA
            try:
                conn = get_db_connection()
                cursor = conn.cursor()
                # WARNING: Always validate 'field' to prevent SQL Injection in production!
                cursor.execute(f"SELECT {field} FROM customers WHERE id=?", (customer_id,))
                data_row = cursor.fetchone()
                conn.close()
                
                if data_row is None:
                    data_value = "No data found for this customer ID."
                else:
                    data_value = data_row[0]
                    
            except sqlite3.OperationalError as e:
                return f"Database Read Error: {e}"
            
            # 2. PASS THE ACTUAL DATA TO THE LLM
            # Include the fetched data value in the LLM prompt
            llm_prompt = (
                f"As a {self.role}, analyze the following data for the field '{field}': "
                f"'{data_value}'. Provide a brief, professional summary (under 30 words)."
            )
            llm_output = await self.run_llm_task(llm_prompt)
            
            # The final output now shows both the raw data and the LLM analysis
            return f"Read {field} (permission granted). **Raw Data:** '{data_value}'. **LLM Analysis:** {llm_output}"

        elif request_type == 'write':
            field = kwargs.get('field')
            value = kwargs.get('value')
            customer_id = kwargs.get('customer_id') 
            
            if not all([field, value, customer_id]):
                return "Error: 'field', 'value', or 'customer_id' parameter missing for write request."
            
            if not self.can_access_field(field, 'write'):
                return f"Access denied for '{self.agent_name}' to write field: **{field}**"
            
            # Perform actual database update
            print(f"ACCESS GRANTED: Writing to {field}...")
            try:
                cursor = self.conn.cursor()
                cursor.execute(f"UPDATE customers SET {field}=? WHERE id=?", (value, customer_id))
                self.conn.commit()
                return f"Field **{field}** updated successfully for customer {customer_id}."
            except sqlite3.OperationalError as e:
                return f"Database Error during write: {e}. (Did you create the 'customers' table?)"
            
        return "Unknown request type"


# --- Main Execution Block (Remains the same) ---
async def main():
    """Initializes DB, creates agents, and demonstrates permission checks."""
    init_db()
    
    try:
        model_to_use = "gemini-2.5-flash" 
        
        doctor_agent = LLM_Agent(
            agent_name="DoctorAgent",
            password="doctorpass", 
            model_name=model_to_use,
            instruction="You are a medical assistant. Only discuss health-related topics."
        )

        grocery_agent = LLM_Agent(
            agent_name="GroceryAgent",
            password="grocerypass",
            model_name=model_to_use,
            instruction="You are a grocery assistant. Only discuss food and order-related topics."
        )
    except PermissionError as e:
        print(f"Agent setup failed: {e}")
        return
    
    print("\n" + "="*50 + "\n")
    print("## 👩‍⚕️ Doctor Agent Permissions Demo\n")
    
    # Doctor READ: Allowed - Should now show Alice's name
    result_doc_read_name = await doctor_agent.run_data_request('read', field='name', customer_id=1)
    print(f"Doctor reading 'name': {result_doc_read_name}")
    
    # Doctor READ: Allowed - Should now show 'Healthy'
    result_doc_read_med = await doctor_agent.run_data_request('read', field='medical_remarks', customer_id=1)
    print(f"Doctor reading 'medical_remarks': {result_doc_read_med}")
    
    # Doctor WRITE: Allowed (Update the data)
    result_doc_write_med = await doctor_agent.run_data_request('write', field='medical_remarks', value='Requires annual physical checkup.', customer_id=1)
    print(f"Doctor writing 'medical_remarks': {result_doc_write_med}")
    
    # Doctor READ: Allowed (Read the updated data)
    result_doc_read_med_update = await doctor_agent.run_data_request('read', field='medical_remarks', customer_id=1)
    print(f"Doctor reading UPDATED 'medical_remarks': {result_doc_read_med_update}")
    
    # Doctor WRITE: Denied 
    result_doc_write_name = await doctor_agent.run_data_request('write', field='name', value='New Name', customer_id=1)
    print(f"Doctor writing 'name': {result_doc_write_name}")
    
    # Doctor READ: Denied
    result_doc_read_grocery = await doctor_agent.run_data_request('read', field='grocery_remarks', customer_id=1)
    print(f"Doctor reading 'grocery_remarks': {result_doc_read_grocery}")


    print("\n" + "="*50 + "\n")
    print("## 🛒 Grocery Agent Permissions Demo\n")

    # Grocery READ: Denied 
    result_gro_read_phone = await grocery_agent.run_data_request('read', field='phone_nr', customer_id=2)
    print(f"Grocery reading 'phone_nr': {result_gro_read_phone}")

    # Grocery READ: Allowed - No data for customer_id=2 in the initial setup, will fetch NULL/None
    result_gro_read_name = await grocery_agent.run_data_request('read', field='name', customer_id=2)
    print(f"Grocery reading 'name': {result_gro_read_name}")
    
    # Grocery WRITE: Allowed
    result_gro_write_gro = await grocery_agent.run_data_request('write', field='grocery_remarks', value='Preferred delivery time 5-7pm', customer_id=1) # Writing to Alice
    print(f"Grocery writing 'grocery_remarks': {result_gro_write_gro}")

    # Grocery READ: Denied 
    result_gro_read_med = await grocery_agent.run_data_request('read', field='medical_remarks', customer_id=1)
    print(f"Grocery reading 'medical_remarks': {result_gro_read_med}")

# Run the asynchronous main function
if __name__ == "__main__":
    try:
        # Create a dummy customers table and insert initial data for customer 1
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY, name TEXT, address TEXT, phone_nr TEXT, medical_remarks TEXT, grocery_remarks TEXT
            );
        """)
        # Insert initial data for customer 1 (Alice) and customer 2 (Bob)
        cursor.execute("INSERT OR IGNORE INTO customers (id, name, address, phone_nr, medical_remarks, grocery_remarks) VALUES (?, ?, ?, ?, ?, ?)", 
                       (1, 'Alice Johnson', '123 Main St', '555-1234', 'Healthy', 'None'))
        cursor.execute("INSERT OR IGNORE INTO customers (id, name, address, phone_nr, medical_remarks, grocery_remarks) VALUES (?, ?, ?, ?, ?, ?)", 
                       (2, 'Bob Smith', '456 Oak Ave', '555-5678', 'Mild Allergy to Peanuts', 'Regular customer'))
        conn.commit()
        conn.close()
        
        asyncio.run(main())
    except ImportError as e:
        print("\n--- ERROR ---\n")
        print(f"Required package not found: {e}")
        print("pip install google-genai bcrypt")
    except Exception as e:
        print(f"\nAn error occurred during execution: {e}")