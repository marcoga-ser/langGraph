# LESSON 5: HUMAN IN THE LOOP
from langgraph.graph import StateGraph, END
from typing import TypedDict, Annotated
import operator
from langchain_core.messages import AnyMessage, SystemMessage, HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langchain_community.tools.tavily_search import TavilySearchResults
from langgraph.checkpoint.sqlite import SqliteSaver

from uuid import uuid4
from langchain_core.messages import AnyMessage, SystemMessage, HumanMessage, AIMessage

"""
In previous examples we've annotated the `messages` state key
with the default `operator.add` or `+` reducer, which always
appends new messages to the end of the existing messages array.

Now, to support replacing existing messages, we annotate the
`messages` key with a customer reducer function, which replaces
messages with the same `id`, and appends them otherwise.
"""
def reduce_messages(left: list[AnyMessage], right: list[AnyMessage]) -> list[AnyMessage]:
    # assign ids to messages that don't have them
    for message in right:
        if not message.id:
            message.id = str(uuid4())
    # merge the new messages with the existing messages
    merged = left.copy()
    for message in right:
        for i, existing in enumerate(merged):
            # replace any existing messages with the same id
            if existing.id == message.id:
                merged[i] = message
                break
        else:
            # append any new messages to the end
            merged.append(message)
    return merged

class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], reduce_messages]
tool = TavilySearchResults(max_results=2)
## Manual Human Approval
class Agent:
    def __init__(self, model, tools, system="", checkpointer=None):
        self.system = system
        graph = StateGraph(AgentState)
        graph.add_node("llm", self.call_openai)
        graph.add_node("action", self.take_action)
        graph.add_conditional_edges("llm", self.exists_action, {True: "action", False: END})
        graph.add_edge("action", "llm")
        graph.set_entry_point("llm")
        self.graph = graph.compile(
            checkpointer=checkpointer,
            interrupt_before=["action"]   #ESTO ES LO QUE HA CAMBIADO Y LO QUE PERMITE AL MODELO HACER UNA PAUSA PARA PREGUNTAR A HUMANO
        )
        self.tools = {t.name: t for t in tools}
        self.model = model.bind_tools(tools) #Y ETSO
        # Igual que self.model, pero obligado a usar una tool
        self.model_forzado = model.bind_tools(tools, tool_choice="required")

    def call_openai(self, state: AgentState):
        messages = state['messages']
        if self.system:
            messages = [SystemMessage(content=self.system)] + messages
        # Si lo último es una pregunta del usuario, obligamos a buscar.
        # Cuando ya ha vuelto la tool, el modelo responde libremente.
        if isinstance(state['messages'][-1], HumanMessage):
            message = self.model_forzado.invoke(messages)
        else:
            message = self.model.invoke(messages)
        return {'messages': [message]}

    def exists_action(self, state: AgentState):
        print(state)
        result = state['messages'][-1]
        return len(result.tool_calls) > 0

    def take_action(self, state: AgentState):
        tool_calls = state['messages'][-1].tool_calls
        results = []
        for t in tool_calls:
            print(f"Calling: {t}")
            result = self.tools[t['name']].invoke(t['args'])
            results.append(ToolMessage(tool_call_id=t['id'], name=t['name'], content=str(result)))
        print("Back to the model!")
        return {'messages': results}
prompt = """You are a smart research assistant. Use the search engine to look up information. \
You are allowed to make multiple calls (either together or in sequence). \
Only look up information when you are sure of what you want. \
If you need to look up some information before asking a follow up question, you are allowed to do that!
"""
model = ChatOpenAI(model="gpt-6-luna", temperature=1, reasoning_effort="none")
messages = [HumanMessage(content="Whats the weather in SF?")]

import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_core.messages import HumanMessage

model = ChatOpenAI(
    model="gpt-6-luna",
    temperature=1,
    reasoning_effort="none"  # necesario para usar tools con gpt-6-luna
)

# Abrimos la conexión
conn = sqlite3.connect(
    "checkpoints.sqlite",
    check_same_thread=False
)

# Creamos la memoria
memory = SqliteSaver(conn)

# Creamos el agente
abot = Agent(
    model,
    [tool],
    system=prompt,
    checkpointer=memory
)
memory.delete_thread("5")

messages = [
    HumanMessage(content="Whats the weather in SF?")
]

thread = {
    "configurable": {"thread_id": "5"}#si pongo 1 igual habria q borraelo por la lesson 4
}

for event in abot.graph.stream({"messages": messages}, thread):
    for v in event.values():
        print(v)
abot.graph.get_state(thread)
abot.graph.get_state(thread).next
for event in abot.graph.stream(None, thread):
    for v in event.values():
        print(v)
abot.graph.get_state(thread)
abot.graph.get_state(thread).next
# conn.close()  <- se cierra al final, todavía usamos la memoria
"""messages = [HumanMessage("Whats the weather in LA?")]
thread = {"configurable": {"thread_id": "6"}}
for event in abot.graph.stream({"messages": messages}, thread):
    for v in event.values():
        print(v)
while abot.graph.get_state(thread).next:
    print("\n", abot.graph.get_state(thread),"\n")
    _input = input("proceed?")
    if _input != "y":
        print("aborting")
        break
    for event in abot.graph.stream(None, thread):
        for v in event.values():
            print(v)"""
### Modify State
memory.delete_thread("7")

messages = [HumanMessage("Whats the current weather in Los Angeles?")]
thread = {"configurable": {"thread_id": "7"}}
for event in abot.graph.stream({"messages": messages}, thread):
    for v in event.values():
        print(v)
current_values = abot.graph.get_state(thread)

for message in current_values.values["messages"]:
    print("Tipo:", type(message).__name__)
    print("Contenido:", message.content)

    if hasattr(message, "tool_calls"):
        print("Tool calls:", message.tool_calls)

    print("-" * 50)
abot.graph.get_state(thread)
current_values = abot.graph.get_state(thread)
current_values.values['messages'][-1]
_id = current_values.values['messages'][-1].tool_calls[0]['id']


current_values.values['messages'][-1].tool_calls = [
    {'name': 'tavily_search_results_json',
  'args': {'query': 'current weather in Louisiana'},
  'id': _id}
]
abot.graph.update_state(thread, current_values.values)
abot.graph.get_state(thread)
for event in abot.graph.stream(None, thread):
    for v in event.values():
        print(v)
### Time travel
states = []
for state in abot.graph.get_state_history(thread):
    print(state)
    print('--')
    states.append(state)
# To fetch the same state as was filmed, the offset below is changed to -3 from -1. This accounts for the initial state __start__ and the first state that are now stored to state memory with the latest version of software.
to_replay = states[-3]
to_replay
for event in abot.graph.stream(None, to_replay.config):
    for k, v in event.items():
        print(v)
### Go back in time and edit
to_replay
_id = to_replay.values['messages'][-1].tool_calls[0]['id']
to_replay.values['messages'][-1].tool_calls = [{'name': 'tavily_search_results_json',
  'args': {'query': 'current weather in LA, accuweather'},
  'id': _id}]
branch_state = abot.graph.update_state(to_replay.config, to_replay.values)
for event in abot.graph.stream(None, branch_state):
    for k, v in event.items():
        if k != "__end__":
            print(v)
### Add message to a state at a given time
to_replay
_id = to_replay.values['messages'][-1].tool_calls[0]['id']
state_update = {"messages": [ToolMessage(
    tool_call_id=_id,
    name="tavily_search_results_json",
    content="54 degree celcius",
)]}
branch_and_add = abot.graph.update_state(
    to_replay.config, 
    state_update, 
    as_node="action")
for event in abot.graph.stream(None, branch_and_add):
    for k, v in event.items():
        print(v)
## BUILD A SMALL GRAPH
class AgentState(TypedDict):
    lnode: str
    scratch: str
    count: Annotated[int, operator.add]
def node1(state: AgentState):
    print(f"node1, count:{state['count']}")
    return {"lnode": "node_1",
            "count": 1,
           }
def node2(state: AgentState):
    print(f"node2, count:{state['count']}")
    return {"lnode": "node_2",
            "count": 1,
           }
def should_continue(state):
    return state["count"] < 3
builder = StateGraph(AgentState)
builder.add_node("Node1", node1)
builder.add_node("Node2", node2)

builder.add_edge("Node1", "Node2")
builder.add_conditional_edges("Node2", 
                              should_continue, 
                              {True: "Node1", False: END})
builder.set_entry_point("Node1")
import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_core.messages import HumanMessage

model = ChatOpenAI(
    model="gpt-6-luna",
    temperature=1,
    reasoning_effort="none"  # necesario para usar tools con gpt-6-luna
)

# Abrimos la conexión
conn1 = sqlite3.connect(
    "checkpoints.sqlite",
    check_same_thread=False
)

# Creamos la memoria
memory1 = SqliteSaver(conn1)

graph = builder.compile(checkpointer=memory1)
memory1.delete_thread("1")  # borra lo de ejecuciones anteriores
thread = {"configurable": {"thread_id": str(1)}}
graph.invoke({"count":0, "scratch":"hi"},thread)
graph.get_state(thread)
conn1.close()
conn.close()