"""Dashboard de telemetria do site skydatasolution.com.br.

Função Python da Vercel. Rotas (todas passam por aqui pelo vercel.json):
  GET  /              painel (pede a senha se não estiver logado)
  GET  /api/dados     JSON com os números (?dias=7|30|90|365 ou ?ano=AAAA[&mes=MM[&dia=DD]]), usado na atualização automática
  POST /entrar        confere a senha e grava o cookie de sessão
  GET  /sair          apaga o cookie

Variáveis de ambiente (configurar no projeto da Vercel):
  SUPABASE_SECRET_KEY        chave secreta do Supabase (Project Settings → API Keys → Secret keys, sb_secret_...) — obrigatória
                             (também aceita a antiga SUPABASE_SERVICE_ROLE_KEY)
  DASHBOARD_SENHA            senha para entrar no painel — obrigatória
  SUPABASE_URL               opcional; padrão = projeto BD_SKYDATASOLUCTION
"""
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "painel")
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://qggvnsoxkjqwsxpfutyi.supabase.co").rstrip("/")
COOKIE = "painel_sky"
PERIODOS = (7, 30, 90, 365)


def _senha():
    return os.environ.get("DASHBOARD_SENHA", "")


def _token():
    # o cookie guarda só uma assinatura derivada da senha, nunca a senha
    return hmac.new(_senha().encode(), b"painel-sky-v1", hashlib.sha256).hexdigest()


def _ler(nome):
    with open(os.path.join(RAIZ, nome), encoding="utf-8") as f:
        return f.read()


def periodo_por_data(ano, mes=None, dia=None):
    """Ano, ano+mês ou ano+mês+dia → (início, fim) como datas ISO; None se inválido."""
    import calendar, datetime
    try:
        ano = int(ano)
        if not 2020 <= ano <= 2100:
            return None
        if not mes:
            return f"{ano}-01-01", f"{ano}-12-31"
        mes = int(mes)
        if not dia:
            return f"{ano}-{mes:02d}-01", f"{ano}-{mes:02d}-{calendar.monthrange(ano, mes)[1]:02d}"
        d = datetime.date(ano, mes, int(dia)).isoformat()
        return d, d
    except (ValueError, TypeError):
        return None


def buscar_dados(dias, inicio=None, fim=None):
    """Chama a função painel_resumo no Supabase (ou lê o exemplo local em modo de teste)."""
    if os.environ.get("PAINEL_EXEMPLO") == "1":
        return json.loads(_ler("exemplo.json"))
    chave = os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not chave:
        raise RuntimeError("Falta configurar SUPABASE_SECRET_KEY nas variáveis de ambiente da Vercel.")
    cab = {"apikey": chave, "Content-Type": "application/json"}
    if not chave.startswith("sb_"):
        cab["Authorization"] = f"Bearer {chave}"  # chave antiga (JWT); a nova sb_secret_ vai só no apikey
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/rpc/painel_resumo",
        data=json.dumps({"p_dias": dias, "p_inicio": inicio, "p_fim": fim}).encode(),
        headers=cab,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Supabase respondeu {e.code}: {e.read().decode()[:200]}")


UUID_RE = __import__("re").compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def marcar_contato(lead_id, marcado):
    """Marca/desmarca o contato de um lead (função lead_marcar_contato: só mexe em status e contatado_em)."""
    if os.environ.get("PAINEL_EXEMPLO") == "1":
        return {"id": lead_id, "status": "contatado" if marcado else "novo", "contatado_em": None}
    chave = os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not chave:
        raise RuntimeError("Falta configurar SUPABASE_SECRET_KEY nas variáveis de ambiente da Vercel.")
    cab = {"apikey": chave, "Content-Type": "application/json"}
    if not chave.startswith("sb_"):
        cab["Authorization"] = f"Bearer {chave}"
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/rpc/lead_marcar_contato",
        data=json.dumps({"p_id": lead_id, "p_marcado": bool(marcado)}).encode(),
        headers=cab, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Supabase respondeu {e.code}: {e.read().decode()[:200]}")


ROTAS = {"/entrar": "entrar", "/api/contato": "contato", "/sair": "sair", "/api/dados": "dados", "/favicon.ico": "robots", "/robots.txt": "robots", "/brasil-uf.json": "geo"}


class handler(BaseHTTPRequestHandler):
    # ── utilidades ──
    def _rota(self):
        """Na Vercel o vercel.json manda ?rota=...; no teste local vale o caminho da URL."""
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        if q.get("rota"):
            return q["rota"][0], url.query
        return ROTAS.get(url.path.rstrip("/"), "painel"), url.query

    def _enviar(self, codigo, corpo, tipo="text/html; charset=utf-8", extra=None):
        dados = corpo.encode() if isinstance(corpo, str) else corpo
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        if "Cache-Control" not in (extra or {}):
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _logado(self):
        if not _senha():
            return False
        for parte in self.headers.get("Cookie", "").split(";"):
            k, _, v = parte.strip().partition("=")
            if k == COOKIE and hmac.compare_digest(v, _token()):
                return True
        return False

    def _login(self, erro=""):
        aviso = "" if _senha() else "Falta configurar DASHBOARD_SENHA nas variáveis de ambiente da Vercel."
        html = _ler("login.html").replace("{{ERRO}}", erro or aviso)
        self._enviar(401 if erro else 200, html)

    def _dias(self, query):
        try:
            d = int(urllib.parse.parse_qs(query).get("dias", ["30"])[0])
        except ValueError:
            d = 30
        return d if d in PERIODOS else 30

    # ── rotas ──
    def _contato(self):
        """Check "contato feito" do quadro Leads para retomar: exige login e pedido vindo do próprio painel."""
        js = "application/json"
        if not self._logado():
            return self._enviar(401, json.dumps({"erro": "faça login de novo"}), js)
        origem = self.headers.get("Origin") or ""
        host = self.headers.get("Host") or ""
        if origem and urllib.parse.urlparse(origem).netloc != host:
            return self._enviar(403, json.dumps({"erro": "origem não permitida"}), js)
        if self.headers.get("X-Painel") != "1":
            return self._enviar(403, json.dumps({"erro": "pedido inválido"}), js)
        tam = min(int(self.headers.get("Content-Length") or 0), 500)
        try:
            corpo = json.loads(self.rfile.read(tam).decode() or "{}")
            lead_id, marcado = str(corpo.get("id", "")).lower(), corpo.get("marcado")
        except (ValueError, AttributeError):
            return self._enviar(400, json.dumps({"erro": "corpo inválido"}), js)
        if not UUID_RE.match(lead_id) or not isinstance(marcado, bool):
            return self._enviar(400, json.dumps({"erro": "dados inválidos"}), js)
        try:
            return self._enviar(200, json.dumps({"lead": marcar_contato(lead_id, marcado)}, default=str), js)
        except Exception as e:  # noqa: BLE001
            return self._enviar(502, json.dumps({"erro": str(e)[:200]}), js)

    def do_GET(self):
        rota, query = self._rota()
        if rota == "sair":
            return self._enviar(303, "", extra={"Location": "/", "Set-Cookie": f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"})
        if rota == "geo":  # contorno dos estados (público, sem dados do site)
            return self._enviar(200, _ler("brasil-uf.json"), "application/json; charset=utf-8", {"Cache-Control": "public, max-age=86400"})
        if rota == "robots":
            return self._enviar(200, "User-agent: *\nDisallow: /\n", "text/plain; charset=utf-8")
        if not self._logado():
            if rota == "dados":
                return self._enviar(401, json.dumps({"erro": "não autorizado"}), "application/json")
            return self._login()
        dias = self._dias(query)
        q = urllib.parse.parse_qs(query)
        per = periodo_por_data(q["ano"][0], q.get("mes", [None])[0], q.get("dia", [None])[0]) if q.get("ano") else None
        try:
            dados = buscar_dados(dias, *(per or (None, None)))
            erro = ""
        except Exception as e:  # mostra o problema no painel em vez de uma página em branco
            dados, erro = {"dias": dias}, str(e)
        if rota == "dados":
            return self._enviar(200 if not erro else 502, json.dumps({"dados": dados, "erro": erro}, default=str), "application/json")
        corpo = json.dumps({"dados": dados, "erro": erro}, default=str).replace("</", "<\\/")
        return self._enviar(200, _ler("painel.html").replace("/*__DADOS__*/null", corpo))

    def do_POST(self):
        if self._rota()[0] == "contato":
            return self._contato()
        if self._rota()[0] != "entrar":
            return self._enviar(404, "não encontrado", "text/plain; charset=utf-8")
        tam = min(int(self.headers.get("Content-Length") or 0), 2000)
        campos = urllib.parse.parse_qs(self.rfile.read(tam).decode(errors="ignore"))
        senha = campos.get("senha", [""])[0]
        if _senha() and hmac.compare_digest(senha.encode(), _senha().encode()):
            return self._enviar(303, "", extra={"Location": "/", "Set-Cookie": f"{COOKIE}={_token()}; Path=/; Max-Age=604800; HttpOnly; Secure; SameSite=Lax"})
        return self._login("Senha incorreta.")
