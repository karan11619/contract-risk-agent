"""
check_setup.py - checks that your API key and model work, and shows which models you can use.
Run:  python check_setup.py
"""
import json

from agent.llm import LLM, get_settings, is_configured


def main():
    s = get_settings()
    print(f"Provider : {s['provider']}")
    print(f"Model    : {s['model'] or '(not set)'}")
    print(f"API key  : {'set (' + s['api_key'][:6] + '...)' if s['api_key'] else 'NOT SET'}")
    if not is_configured():
        print("\n❌ Not configured. Open the .env file and fill in PROVIDER, API_KEY and MODEL (see README.md).")
        return
    from openai import OpenAI

    client = OpenAI(api_key=s["api_key"], base_url=s["base_url"])
    try:
        models = sorted(m.id for m in client.models.list().data)
        print(f"\nModels your key can use ({len(models)}):")
        for m in models[:40]:
            print("   ", m.removeprefix("models/"))
    except Exception as e:
        print(f"\n❌ Could not connect: {e}\n   Check that the API key is correct and PROVIDER matches the key.")
        return

    print("\nTesting a tool call with your model...")
    llm = LLM()
    tool = [{"type": "function", "function": {"name": "add", "description": "Add two numbers",
             "parameters": {"type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
                            "required": ["a", "b"]}}}]
    try:
        msg = llm.chat([{"role": "user", "content": "Use the add tool to add 2 and 3."}], tools=tool)
    except Exception as e:
        print(f"❌ The model returned an error: {e}\n   Pick another MODEL from the list above and update .env.")
        return
    if msg.tool_calls:
        print(f"✅ Success! The model called: {msg.tool_calls[0].function.name}({json.loads(msg.tool_calls[0].function.arguments)})")
        print("   You are ready. Start the app with run.bat (or: streamlit run app.py)")
    else:
        print(f"⚠️  The model answered without using the tool: {msg.content!r}\n"
              "   It may not support tools well. Try another model from the list.")


if __name__ == "__main__":
    main()
