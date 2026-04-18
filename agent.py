#!/usr/bin/env python3
"""
Life Optimization Agent (LPI) - Level 3 Submission

An explainable AI system that helps users analyze personal productivity, 
stress, and focus issues using SMILE methodology and LPI tools.

This agent applies SMILE methodology to real-world human problems like 
productivity and mental clarity, instead of generic queries.

Requirements:
  - Node.js (for the LPI MCP server)
  - Ollama running locally (ollama serve)
  - A pulled model: ollama pull qwen2.5:1.5b
  - Python 3.10+
  - requests: pip install requests

Usage:
  cd lpi-developer-kit
  npm run build
  python agent.py "I feel unproductive and distracted"
"""

import json
import subprocess
import sys
import requests

# --- Configuration ---
import os as _os
_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "."))
LPI_SERVER_CMD = ["node", _os.path.join(_REPO_ROOT, "dist", "src", "index.js")]
LPI_SERVER_CWD = _REPO_ROOT
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen2.5:1.5b"


def call_mcp_tool(process, tool_name: str, arguments: dict) -> str:
    """
    Send a JSON-RPC request to the MCP server and return the text result.
    Includes error handling for MCP connection issues.
    """
    try:
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        }
        process.stdin.write(json.dumps(request) + "\n")
        process.stdin.flush()

        line = process.stdout.readline()
        if not line:
            return f"[ERROR] No response from MCP server for {tool_name}"
        
        resp = json.loads(line)
        if "result" in resp and "content" in resp["result"]:
            return resp["result"]["content"][0].get("text", "")
        if "error" in resp:
            return f"[ERROR] {resp['error'].get('message', 'Unknown error')}"
        return "[ERROR] Unexpected response format"
    
    except json.JSONDecodeError as e:
        return f"[ERROR] Failed to parse MCP response for {tool_name}: {e}"
    except Exception as e:
        return f"[ERROR] MCP connection error for {tool_name}: {e}"


def query_ollama(prompt: str) -> str:
    """
    Send a prompt to Ollama and return the full response.
    Includes error handling for Ollama connection issues.
    """
    try:
        resp = requests.post(
            OLLAMA_URL,
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json().get("response", "[No response from model]")
    
    except requests.ConnectionError:
        return "[ERROR] Cannot connect to Ollama. Is it running? (ollama serve)"
    except requests.Timeout:
        return "[ERROR] Ollama request timed out."
    except Exception as e:
        return f"[ERROR] Ollama error: {e}"


def extract_insights(tool_outputs: dict) -> dict:
    """
    Extract and summarize useful insights from LPI tool outputs.
    Instead of raw data, we provide structured summaries.
    """
    insights = {}
    
    # Process query_knowledge results
    if "query_knowledge" in tool_outputs:
        knowledge_text = tool_outputs["query_knowledge"]
        # Extract key themes and patterns
        if "productivity" in knowledge_text.lower() or "focus" in knowledge_text.lower():
            insights["knowledge_theme"] = "productivity_and_focus_patterns"
        elif "stress" in knowledge_text.lower() or "mental" in knowledge_text.lower():
            insights["knowledge_theme"] = "mental_health_management"
        else:
            insights["knowledge_theme"] = "general_optimization"
        
        # Limit to most relevant content
        insights["knowledge_summary"] = knowledge_text[:800] + "..." if len(knowledge_text) > 800 else knowledge_text
    
    # Process get_insights results
    if "get_insights" in tool_outputs:
        insights_text = tool_outputs["get_insights"]
        # Extract actionable patterns
        if "system" in insights_text.lower() and "pattern" in insights_text.lower():
            insights["insights_type"] = "systemic_patterns"
        elif "behavior" in insights_text.lower():
            insights["insights_type"] = "behavioral_analysis"
        else:
            insights["insights_type"] = "general_insights"
        
        insights["insights_summary"] = insights_text[:600] + "..." if len(insights_text) > 600 else insights_text
    
    return insights


def build_structured_prompt(user_question: str, insights: dict, tool_outputs: dict) -> str:
    """
    Build a structured prompt for the LLM that asks for specific sections.
    This ensures consistent, explainable output format.
    """
    prompt = f"""You are a Life Optimization Advisor using SMILE methodology. 
Analyze the user's problem using the provided context and generate a structured response.

USER PROBLEM: {user_question}

CONTEXT FROM LPI TOOLS:
- Knowledge Base: {insights.get('knowledge_summary', 'No relevant knowledge found')}
- System Insights: {insights.get('insights_summary', 'No insights available')}

Generate your response in EXACTLY this format:

Problem:
[Briefly restate and validate the user's problem in 1-2 sentences]

Analysis:
[Apply SMILE methodology to analyze the problem. Consider system definition, 
requirements, design patterns, implementation challenges, and evaluation methods. 
Focus on root causes and systemic patterns, not just symptoms.]

Suggestions:
[Provide 3-4 actionable suggestions based on SMILE analysis. Each suggestion should 
be practical, specific, and tied to the analysis above.]

Sources:
[Tool 1: query_knowledge] -> {insights.get('knowledge_theme', 'general_analysis')}
[Tool 2: get_insights] -> {insights.get('insights_type', 'system_analysis')}

Important: Be specific, practical, and show deep understanding of human behavior 
and systems thinking. Avoid generic advice."""
    
    return prompt


def run_agent(question: str):
    """
    Main agent loop: gather context from LPI tools, extract insights, 
    and generate structured analysis using LLM.
    """
    print(f"\n{'='*60}")
    print(f"  Life Optimization Agent (LPI)")
    print(f"  Analyzing: {question}")
    print(f"{'='*60}\n")

    # Start the MCP server as a subprocess
    try:
        proc = subprocess.Popen(
            LPI_SERVER_CMD,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=LPI_SERVER_CWD,
        )
    except Exception as e:
        print(f"[ERROR] Failed to start MCP server: {e}")
        print("Make sure 'npm run build' has been run in the repository root.")
        return

    # MCP initialization handshake
    try:
        init_req = {
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "life-optimization-agent", "version": "1.0.0"},
            },
        }
        proc.stdin.write(json.dumps(init_req) + "\n")
        proc.stdin.flush()
        proc.stdout.readline()  # read init response

        # Send initialized notification
        notif = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        proc.stdin.write(json.dumps(notif) + "\n")
        proc.stdin.flush()
    except Exception as e:
        print(f"[ERROR] MCP initialization failed: {e}")
        proc.terminate()
        return

    # --- Step 1: Gather context from LPI tools ---
    tool_outputs = {}
    tools_used = []

    print("[1/2] Querying knowledge base for relevant patterns...")
    knowledge_result = call_mcp_tool(proc, "query_knowledge", {"query": question})
    tool_outputs["query_knowledge"] = knowledge_result
    tools_used.append(("query_knowledge", {"query": question}))
    
    if knowledge_result.startswith("[ERROR]"):
        print(f"   Warning: {knowledge_result}")

    print("[2/2] Getting system insights for analysis...")
    insights_result = call_mcp_tool(proc, "get_insights", {"query": question})
    tool_outputs["get_insights"] = insights_result
    tools_used.append(("get_insights", {"query": question}))
    
    if insights_result.startswith("[ERROR]"):
        print(f"   Warning: {insights_result}")

    # Clean up MCP server
    proc.terminate()
    proc.wait(timeout=5)

    # --- Step 2: Extract insights and build structured prompt ---
    print("\nExtracting key insights from tool outputs...")
    insights = extract_insights(tool_outputs)
    
    print("Building structured analysis prompt...")
    prompt = build_structured_prompt(question, insights, tool_outputs)

    # --- Step 3: Generate analysis with LLM ---
    print("\nGenerating analysis with local LLM...")
    answer = query_ollama(prompt)

    if answer.startswith("[ERROR]"):
        print(f"\n[ERROR] LLM generation failed: {answer}")
        print("\nFalling back to basic analysis without LLM...")
        answer = f"""Problem: {question}

Analysis: Based on the tool outputs, this appears to be a personal optimization challenge. 
The knowledge base suggests considering systematic approaches, while the insights indicate 
the need for behavioral pattern analysis.

Suggestions: 
1. Track your current patterns for 1-2 weeks
2. Identify specific triggers for the issue
3. Implement small, measurable changes
4. Evaluate and iterate based on results

Sources:
[Tool 1: query_knowledge] -> {insights.get('knowledge_theme', 'analysis')}
[Tool 2: get_insights] -> {insights.get('insights_type', 'analysis')}"""

    # --- Step 4: Print explainable result ---
    print(f"\n{'='*60}")
    print("  LIFE OPTIMIZATION ANALYSIS")
    print(f"{'='*60}\n")
    print(answer)

    print(f"\n{'='*60}")
    print("  PROVENANCE (tools used)")
    print(f"{'='*60}")
    for i, (name, args) in enumerate(tools_used, 1):
        args_str = json.dumps(args) if args else "(no args)"
        print(f"  [{i}] {name} {args_str}")
    print()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: python agent.py "Your life optimization question"')
        print('Example: python agent.py "I feel unproductive and distracted"')
        print('Example: python agent.py "I struggle with focus during work"')
        sys.exit(1)
    
    run_agent(sys.argv[1])
