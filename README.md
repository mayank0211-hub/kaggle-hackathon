# Gemini Agent RBAC & Multi-Agent Demo

This repository demonstrates how to build secure, role-based LLM agents using Google's Gemini models and the Google Agent Development Kit (ADK). It showcases two main concepts: Role-Based Access Control (RBAC) for agents and multi-agent orchestration.

## Features

*   **Role-Based Access Control (RBAC)**: Implements a permission system where agents (e.g., "DoctorAgent", "GroceryAgent") have specific read/write access to database fields.
    *   **DoctorAgent**: Can read medical remarks but cannot read grocery remarks.
    *   **GroceryAgent**: Can read/write grocery remarks but cannot access medical data.
*   **Multi-Agent Orchestration**: Uses `google-adk` to manage and coordinate multiple agents.
*   **Database Integration**: Uses SQLite to store agent credentials, permissions, and customer data.
*   **Gemini Integration**: Leverages Google's Gemini models for natural language processing and agent reasoning.

## Prerequisites

*   Python 3.x
*   A Google Cloud Project with the Gemini API enabled.
*   A Gemini API Key.

## Installation

1.  **Clone the repository**:
    ```bash
    git clone <repository_url>
    cd kaggle-google-hackathon
    ```

2.  **Install dependencies**:
    ```bash
    pip install -r test_gemini_v2/requirements.txt
    ```

3.  **Set up Environment Variables**:
    *   Create a `.env` file in the `test_gemini_v2` directory (or root, depending on how you run it).
    *   Add your Gemini API key and database name:
        ```env
        GEMINI_API_KEY=your_actual_api_key_here
        DATABASE_NAME=app_database.db
        ```

## Usage

### 1. Single-Agent RBAC Demo

This script demonstrates the core permission logic. It initializes the database, creates agents, and attempts various read/write operations to show permissions in action.

```bash
python test_gemini_v2/main.py
```

**What to expect:**
*   You will see output showing "DoctorAgent" successfully reading medical data but failing to read grocery data.
*   "GroceryAgent" will successfully write grocery data but fail to read medical data.

### 2. Multi-Agent ADK Demo

This script uses the Google Agent Development Kit to run a more complex, interactive session where agents are orchestrated to handle user queries.

```bash
python test_gemini_v2/multi_agents.py
```

**What to expect:**
*   The script initializes the ADK app with "DoctorAgent" and "GroceryAgent".
*   It runs a sample query ("Hello! My name is Alice. What is my phone number?") through the `doctor_app_compacting` application.
*   The agents collaborate (or work individually) to answer the user's request based on their tools and permissions.

## Project Structure

*   `test_gemini_v2/main.py`: Main script for the RBAC demonstration. Contains the `LLM_Agent` class and permission logic.
*   `test_gemini_v2/multi_agents.py`: Script for the multi-agent ADK demonstration.
*   `test_gemini_v2/requirements.txt`: List of Python dependencies.
