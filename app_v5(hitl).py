from bot_v6_HITL_adv import chatbot, get_all_threads, ingest_rag_document
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langgraph.types import Command
import os
import tempfile
import streamlit as st
import uuid


# Generate a unique thread ID for each new conversation
def generate_thread_id():
    return str(uuid.uuid4())


# Add a new thread ID to the conversation list
def add_thread(thread_id):

    # Prevent the same thread from being added multiple times
    if thread_id not in st.session_state["chat_threads"]:
        st.session_state["chat_threads"].append(thread_id)


# Create a completely new chat conversation
def reset_chat():

    # Generate and assign a new thread ID
    st.session_state["thread_id"] = generate_thread_id()

    # Clear the current chat messages from the UI
    st.session_state["message_history"] = []

    # Add the new thread to the conversation list
    add_thread(st.session_state["thread_id"])


# Load a previous conversation from the LangGraph checkpointer
def load_conversation(thread_id):

    # Get the saved state for the selected thread
    state = chatbot.get_state(
        config={
            "configurable": {
                "thread_id": thread_id
            }
        }
    )

    # Return saved messages
    # Return an empty list if no messages are available
    return state.values.get("messages", [])


# Build LangGraph config for the active thread
def get_config(thread_id):
    return {
        "configurable": {"thread_id": thread_id},
        "metadata": {
            "thread_id": thread_id
        },
        "run_name": "chat_trace",
    }
