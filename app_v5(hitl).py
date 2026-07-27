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


# Stream assistant tokens and tool status updates for a graph run or resume
def stream_chat_response(input_payload, config):
    with st.chat_message("assistant"):
        # Use a mutable holder so the generator can set/modify it
        status_holder = {"box": None}

        def ai_only_stream():
            for message_chunk, metadata in chatbot.stream(
                input_payload,
                config=config,
                stream_mode="messages",
            ):
                # Lazily create & update the SAME status container when any tool runs
                if isinstance(message_chunk, ToolMessage):
                    tool_name = getattr(message_chunk, "name", "tool")
                    if status_holder["box"] is None:
                        status_holder["box"] = st.status(
                            f"🔧 Using `{tool_name}` …", expanded=True
                        )
                    else:
                        status_holder["box"].update(
                            label=f"🔧 Using `{tool_name}` …",
                            state="running",
                            expanded=True,
                        )

                # Stream ONLY assistant tokens
                if isinstance(message_chunk, AIMessage) and message_chunk.content:
                    yield message_chunk.content

        ai_message = st.write_stream(ai_only_stream())

        # Finalize only if a tool was actually used
        if status_holder["box"] is not None:
            status_holder["box"].update(
                label="✅ Tool finished", state="complete", expanded=False
            )

    if ai_message:
        st.session_state["message_history"].append({
            "role": "assistant",
            "content": ai_message
        })

    return ai_message


# Display the main application title
st.title("Agentic Chatbot with LangGraph")


# Create message_history when the app runs for the first time
if "message_history" not in st.session_state:
    st.session_state["message_history"] = []


# Create a thread ID when the app runs for the first time
if "thread_id" not in st.session_state:
    st.session_state["thread_id"] = generate_thread_id()


# Create a list for storing all conversation thread IDs
if "chat_threads" not in st.session_state:
    st.session_state["chat_threads"] = get_all_threads()

# Track the currently indexed PDF so Streamlit reruns do not re-embed it
if "ingested_file" not in st.session_state:
    st.session_state["ingested_file"] = None


# Add the current thread to the conversation list
add_thread(st.session_state["thread_id"])


# ========================= Sidebar PDF upload =========================

st.sidebar.title("Document Upload")
uploaded_file = st.sidebar.file_uploader(
    "Upload a PDF document",
    type=["pdf"],
    help="Upload a PDF to index it for RAG question answering.",
)

if uploaded_file is not None:
    file_signature = (uploaded_file.name, uploaded_file.size)
    if st.session_state["ingested_file"] != file_signature:
        with st.sidebar.status(f"Indexing `{uploaded_file.name}`...", expanded=True) as status:
            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                    tmp_file.write(uploaded_file.getvalue())
                    tmp_path = tmp_file.name
                ingest_rag_document(tmp_path)
                st.session_state["ingested_file"] = file_signature
                status.update(label=f"Indexed `{uploaded_file.name}`", state="complete", expanded=False)
            except Exception as exc:
                status.update(label=f"Failed to index `{uploaded_file.name}`", state="error", expanded=True)
                st.sidebar.error(f"Ingestion error: {exc}")
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    os.remove(tmp_path)
    else:
        st.sidebar.success(f"Active PDF: {uploaded_file.name}")
else:
    st.session_state["ingested_file"] = None

st.sidebar.divider()


# ========================= Sidebar threading feature =========================

# Display the sidebar title
st.sidebar.title("My Conversations")


# Create a button for starting a new conversation
if st.sidebar.button("New Chat"):

    # Reset the current chat and create a new thread
    reset_chat()

    # Rerun the Streamlit app to update the interface
    st.rerun()


# Display all conversation threads in reverse order
# This shows the newest conversation first
for thread_id in st.session_state["chat_threads"][::-1]:

    # Create one sidebar button for every conversation
    if st.sidebar.button(
        str(thread_id),
        key=thread_id
    ):

        # Set the selected thread as the current thread
        st.session_state["thread_id"] = thread_id

        # Load the messages saved under the selected thread
        messages = load_conversation(thread_id)

        # Temporary list for converting LangChain messages
        # into Streamlit's required message format
        temp_messages = []

        # Loop through all saved messages
        for message in messages:

            # Check whether the message was sent by the user
            if isinstance(message, HumanMessage):
                role = "user"

            # Check whether the message was sent by the AI
            elif isinstance(message, AIMessage):
                if not message.content:
                    continue
                role = "assistant"

            # Ignore other message types, such as ToolMessage
            else:
                continue

            # Convert the LangChain message into a dictionary
            temp_messages.append({
                "role": role,
                "content": message.content
            })

        # Replace the current UI history with the selected conversation
        st.session_state["message_history"] = temp_messages

        # Rerun the application to display the loaded messages
        st.rerun()


# ========================= Main chat interface =========================

# Display all messages from the currently selected conversation
for message in st.session_state["message_history"]:

    # Create either a user chat bubble or assistant chat bubble
    with st.chat_message(message["role"]):

        # Display the message content
        st.text(message["content"])


# Check if the current thread is paused on a Human-in-the-Loop interrupt
CONFIG = get_config(st.session_state["thread_id"])
current_state = chatbot.get_state(config=CONFIG)
pending_interrupts = current_state.interrupts

if pending_interrupts:
    prompt_text = pending_interrupts[0].value
    with st.container(border=True):
        st.warning(f"⏸️ Human approval required: {prompt_text}")
        col1, col2 = st.columns(2)
        approve_clicked = col1.button("✅ Approve", key="hitl_approve", use_container_width=True)
        decline_clicked = col2.button("❌ Decline", key="hitl_decline", use_container_width=True)

    if approve_clicked or decline_clicked:
        decision = "yes" if approve_clicked else "no"
        stream_chat_response(Command(resume=decision), CONFIG)
        st.rerun()


# Create the chat input box (disabled while waiting for human approval)
user_input = st.chat_input(
    "Approve or decline the pending action above..." if pending_interrupts else "Type here",
    disabled=bool(pending_interrupts),
)


# Run this block after the user submits a message
if user_input:

    # Save the user's message in Streamlit session state
    st.session_state["message_history"].append({
        "role": "user",
        "content": user_input
    })

    # Display the user's message in the chat interface
    with st.chat_message("user"):
        st.text(user_input)

    stream_chat_response({"messages": [HumanMessage(content=user_input)]}, CONFIG)

    # If the graph paused for human approval during streaming, rerun to show approval UI
    if chatbot.get_state(config=CONFIG).interrupts:
        st.rerun()
