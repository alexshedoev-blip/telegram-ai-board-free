import asyncio
from openai import AsyncOpenAI
from .prompts import SYSTEM_BASE,ROUTER_PROMPT,BOARD_SYNTHESIS

class LLMHub:
    def __init__(self,gk,ok,gm,om):
        self.groq=AsyncOpenAI(api_key=gk,base_url="https://api.groq.com/openai/v1")
        self.openrouter=AsyncOpenAI(api_key=ok,base_url="https://openrouter.ai/api/v1")
        self.groq_model,self.openrouter_model=gm,om
    def msgs(self,prompt,history,system,pctx=""):
        if pctx: system += "\n\nАКТИВНЫЙ ПРОЕКТ:\n"+pctx
        return [{"role":"system","content":system}]+history+[{"role":"user","content":prompt}]
    async def ask_groq(self,prompt,history=None,system=SYSTEM_BASE,project_context=""):
        r=await self.groq.chat.completions.create(model=self.groq_model,messages=self.msgs(prompt,history or [],system,project_context),temperature=0.3)
        return (r.choices[0].message.content or "").strip()
    async def ask_openrouter(self,prompt,history=None,system=SYSTEM_BASE,project_context=""):
        r=await self.openrouter.chat.completions.create(model=self.openrouter_model,messages=self.msgs(prompt,history or [],system,project_context),temperature=0.3)
        return (r.choices[0].message.content or "").strip()
    async def auto_route(self,prompt):
        r=await self.groq.chat.completions.create(model=self.groq_model,messages=[{"role":"system","content":ROUTER_PROMPT},{"role":"user","content":prompt}],temperature=0)
        x=(r.choices[0].message.content or "").strip().upper(); return x if x in {"GROQ","OPENROUTER","DUAL","BOARD"} else "GROQ"
    async def dual(self,prompt,history=None,project_context=""):
        a,b=await asyncio.gather(self.ask_groq(prompt,history,project_context=project_context),self.ask_openrouter(prompt,history,project_context=project_context))
        return await self.ask_groq(f"Запрос:\n{prompt}\n\nGROQ:\n{a}\n\nOPENROUTER:\n{b}\n\nСопоставь ответы и дай единый практический вывод.",[],project_context=project_context)
    async def board(self,prompt,history=None,project_context=""):
        a,b=await asyncio.gather(self.ask_groq("Как инвестиционный аналитик оцени:\n"+prompt,history,project_context=project_context),self.ask_openrouter("Как независимый критик инвестиционного комитета оцени:\n"+prompt,history,project_context=project_context))
        return await self.ask_groq(f"ИСХОДНЫЙ ЗАПРОС:\n{prompt}\n\nАНАЛИТИК:\n{a}\n\nКРИТИК:\n{b}",[],BOARD_SYNTHESIS,project_context)
