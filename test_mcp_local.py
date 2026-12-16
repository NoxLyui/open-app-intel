import asyncio
import json
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def smoke(config):
    assert config["enabled"]
    t = config["transport"]
    params = StdioServerParameters(command=t["command"], args=t["args"])
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert len(tools) == 4 and all(t.annotations.readOnlyHint for t in tools)
            for name, args in [
                ("coverage", {}),
                ("chart", {"country":"tw","platform":"ios","limit":3}),
                ("search_apps", {"keyword":"ChatGPT"}),
                ("install_history", {"app_id":"com.openai.chatgpt"}),
                ("install_history", {"app_id":"com.openai.chatgpt","monthly":True}),
            ]:
                result = await client.call_tool(name,args)
                assert not result.isError and result.content, result
                print(name, result.content[0].text[:190])
            bad = await client.call_tool("chart",{"country":"tw","platform":"ios","day":"../"})
            assert bad.isError


if __name__ == "__main__":
    asyncio.run(smoke(json.load(sys.stdin)))
