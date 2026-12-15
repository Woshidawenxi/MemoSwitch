from html import escape as esc


def render(cards, pending):
    out = [
        """<!doctype html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>MemoSwitch · 证据审阅</title>
<style>body{background:#f6f7f1;color:#133e37;font:16px/1.75 system-ui;margin:4vh auto;max-width:850px;padding:16px;overflow-wrap:anywhere}header{position:sticky;top:0;background:#133e37;color:white;padding:15px 25px;border-radius:16px}article{margin:20px 0;padding:24px;background:white;border-radius:18px}blockquote{margin:12px 0;padding:16px;background:#eff5ec;white-space:pre-wrap}button,input,select{font:inherit;padding:8px;border:1px solid #b4c9ba;border-radius:8px}button{background:#d9efae;cursor:pointer}input{width:60%}small{color:#467462}h2{margin:6px 0}</style><h1>MemoSwitch　证据审阅</h1>
<p>先核对原话、角色和日期。相同主题和范围仅选一条当前版本。未选内容不会进入本次导出。请在本地保存决定后用 review 应用。每次导出仅包含此次选中的条目。</p>""",
        f'<header>候选 {len(cards)}　待抽取 {pending}　<button onclick="exportFile()">保存审阅决定 ↓</button></header>',
    ]
    for k, c in sorted(cards.items(), key=lambda x: x[1]["topic"]):
        out.append(
            f'<article id="{k}"><small>'
            + esc(" / ".join(c[x] for x in ("platform", "account", "dimension")))
            + f'</small><h2>{esc(c["topic"])}</h2>{esc(c["claim"])}<p>{esc(c["scope"])}</p>'
        )
        for s in c["sources"]:
            out.append(
                "<blockquote>"
                + esc(s["quote"])
                + "<br><small>"
                + esc(str(s["time"] or "时间未知") + " · " + s["role"] + " · " + s["ref"])
                + "</small></blockquote>"
            )
        disabled = c["indirect"] and c["dimension"] == "兴趣"
        out.append(
            '<select><option value="">待定</option>'
            + (
                "<option disabled>需本人确认兴趣</option>"
                if disabled
                else '<option value="accept">保留</option>'
            )
            + '<option value="reject">拒绝</option><option value="superseded">被替代</option></select> <input placeholder="写下理由"></article>'
        )
    out.append(
        """<script>
function exportFile(){
 let result={}
 for(let a of document.querySelectorAll('article')){
 let status=a.querySelector('select').value,reason=a.querySelector('input').value.trim()
 if(status&&!reason)return a.querySelector('input').focus()
 if(status)result[a.id]={status,reason}
 }
 if(!Object.keys(result).length)return alert('请先选择条目')
 let a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify(result)],{type:'application/json'}))
 a.download='decisions.json'
 a.click()
}
</script></html>"""
    )
    return "".join(out)
