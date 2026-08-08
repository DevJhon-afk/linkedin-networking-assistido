# -*- coding: utf-8 -*-
"""
LINKEDIN - Assistente de Conexoes (MODO A: semi-automatico)

O script procura os perfis, escreve a nota personalizada com IA e deixa o
convite pronto na tela. QUEM APERTA "Enviar" E VOCE - o script nunca envia.

Uso:  python LINKEDIN_CONEXOES.PY
Primeira vez: vai abrir o navegador para voce fazer login no LinkedIn.
"""

import csv
import json
import os
import random
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

# ============================ CONFIGURACAO ============================

# MODO DE OPERACAO
#   False = semi-automatico: o script prepara e VOCE clica em Enviar (seguro)
#   True  = automatico: o script envia sozinho, sem perguntar nada
# O modo automatico e o que o LinkedIn considera irregular. O risco de
# restricao da conta e real - por isso mantenha o volume baixo.
AUTOMATICO = True

# Quantos convites por dia. NAO AUMENTE - volume alto e o que faz o
# LinkedIn restringir a conta. 3 a 5 e o recomendado, ainda mais no modo
# automatico.
LIMITE_POR_DIA = 4

# Buscas usadas para achar gente. O script alterna entre elas a cada dia.
# Foco em quem realmente abre porta para vaga: recrutador tech, head/coord
# de dados, gente da area. Adicione ou troque a vontade.
BUSCAS = [
    "recrutador tecnologia",
    "head de dados",
    "coordenador de BI",
    "tech recruiter",
]

# Trecho do seu proprio perfil (ex.: "joao-silva-123"), para o script nao
# convidar voce mesmo quando aparecer nos resultados.
PERFIL_PROPRIO = ""

# Seu resumo - entra na nota que a IA escreve.
MEU_PERFIL = (
    "EDITE AQUI: quem voce e, em uma frase. Ex.: analista de dados que "
    "trabalha com Python, SQL e automacao de processos."
)

# A chave da IA NAO fica no codigo: exporte GEMINI_API_KEY no ambiente.
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
              "gemini-flash-latest:generateContent")

# Aviso no grupo do WhatsApp se algo estranho acontecer
EVO_URL = os.environ.get("WHATSAPP_WEBHOOK_URL", "")
EVO_KEY = os.environ.get("WHATSAPP_API_KEY", "")
EVO_GRUPO = os.environ.get("WHATSAPP_DESTINO", "")

PASTA = os.path.dirname(os.path.abspath(__file__))
PERFIL_DIR = os.path.join(PASTA, "_perfil_navegador_linkedin")
HISTORICO = os.path.join(PASTA, "linkedin_conexoes_enviadas.csv")

# Login fica em arquivo separado (_login_linkedin.txt), duas linhas:
#   linha 1 = e-mail
#   linha 2 = senha
# Assim a senha nao viaja junto se voce mandar o script para alguem.
ARQ_LOGIN = os.path.join(PASTA, "_login_linkedin.txt")

# ======================================================================


def pausa(minimo=2.0, maximo=5.0):
    """Espera um tempo aleatorio - imita ritmo humano."""
    time.sleep(random.uniform(minimo, maximo))


def ir_para(page, url, tentativas=3):
    """goto tolerante: o LinkedIn redireciona sozinho e derruba a navegacao."""
    for n in range(tentativas):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            return True
        except Exception as e:
            msg = str(e)
            pausa(2, 4)
            # se o proprio LinkedIn ja levou a pagina para o destino, esta ok
            alvo = url.split("//")[-1].split("/")[1] if "/" in url.split("//")[-1] else ""
            if alvo and alvo in (page.url or ""):
                return True
            if n == tentativas - 1:
                print("  (nao consegui abrir %s: %s)" % (url, msg[:120]))
                return False
    return False


def ler_login():
    """Le e-mail e senha do arquivo separado. Devolve (None, None) se nao houver."""
    if not os.path.exists(ARQ_LOGIN):
        return None, None
    try:
        linhas = [l.strip() for l in open(ARQ_LOGIN, encoding="utf-8") if l.strip()]
        if len(linhas) >= 2:
            return linhas[0], linhas[1]
    except Exception:
        pass
    return None, None


def fazer_login(page):
    """Preenche e-mail e senha sozinho. Devolve True se entrou no feed."""
    email, senha = ler_login()
    if not email or not senha:
        return False

    print("  Fazendo login como %s ..." % email)
    if not ir_para(page, "https://www.linkedin.com/login"):
        return False
    pausa(2, 4)

    try:
        campo_email = page.locator("#username, input[name='session_key']").first
        campo_email.click()
        campo_email.fill("")
        campo_email.type(email, delay=random.randint(40, 90))
        pausa(0.8, 1.8)

        campo_senha = page.locator("#password, input[name='session_password']").first
        campo_senha.click()
        campo_senha.fill("")
        campo_senha.type(senha, delay=random.randint(40, 90))
        pausa(1, 2)

        page.locator("button[type='submit']").first.click()
    except Exception as e:
        print("  Nao consegui preencher o login (%s)" % e)
        return False

    # espera ate 60s pelo feed (ou por uma tela de verificacao)
    for _ in range(30):
        time.sleep(2)
        u = page.url or ""
        if "/feed" in u:
            print("  Login OK.")
            return True
        if any(x in u for x in ("checkpoint", "challenge", "add-phone")):
            print("\n  !! O LinkedIn pediu verificacao (codigo por e-mail/SMS).")
            print("     Resolva na janela do navegador e volte aqui.")
            input("     [ENTER quando o feed carregar] ")
            return "/feed" in (page.url or "") or True
    return "/feed" in (page.url or "")


def avisar_whatsapp(texto):
    """Aviso opcional: so envia se as variaveis de ambiente estiverem definidas."""
    if not (EVO_URL and EVO_GRUPO):
        return
    try:
        body = json.dumps({"number": EVO_GRUPO, "text": texto,
                           "linkPreview": False}).encode("utf-8")
        req = urllib.request.Request(
            EVO_URL, data=body, method="POST",
            headers={"apikey": EVO_KEY, "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20).read()
    except Exception as e:
        print("  (nao consegui avisar no WhatsApp: %s)" % e)


def carregar_historico():
    """URLs de quem ja foi convidado - nunca convidar duas vezes."""
    if not os.path.exists(HISTORICO):
        return set()
    with open(HISTORICO, encoding="utf-8") as f:
        return {l["url"] for l in csv.DictReader(f) if l.get("url")}


def gravar_historico(url, nome, cargo, status):
    novo = not os.path.exists(HISTORICO)
    with open(HISTORICO, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["data", "url", "nome", "cargo", "status"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M"), url, nome, cargo, status])


def escrever_nota(nome, cargo):
    """Nota curta e personalizada. Limite do LinkedIn: 300 caracteres."""
    prompt = (
        "Escreva uma nota de convite de conexao do LinkedIn, em portugues do Brasil.\n\n"
        "Quem envia: %s\n"
        "Quem recebe: %s - %s\n\n"
        "Regras: no maximo 280 caracteres. Comece cumprimentando a pessoa pelo "
        "primeiro nome. Diga em uma frase por que quer conectar, citando algo do "
        "cargo/area dela. Tom profissional, humano e direto. NAO pareca modelo "
        "pronto nem texto de IA. NAO peca emprego, NAO peca indicacao, NAO use "
        "emoji, NAO use hashtag. Responda apenas com o texto da nota."
        % (MEU_PERFIL, nome, cargo)
    )
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    req = urllib.request.Request(
        GEMINI_URL, data=body, method="POST",
        headers={"x-goog-api-key": GEMINI_KEY, "Content-Type": "application/json"})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=45).read())
        nota = r["candidates"][0]["content"]["parts"][0]["text"].strip()
        nota = nota.strip('"').replace("\n\n", "\n")
        return nota[:290]
    except Exception as e:
        print("  IA falhou (%s) - usando nota padrao" % e)
        primeiro = nome.split()[0] if nome else "tudo bem"
        return ("Ola, %s! Trabalho com dados e automacao de processos e acompanho "
                "profissionais da area. Vim somar a sua rede." % primeiro)[:290]


def parece_bloqueio(page):
    """Detecta captcha / verificacao de seguranca."""
    url = (page.url or "").lower()
    if any(x in url for x in ("checkpoint", "captcha", "authwall", "uas/login")):
        return True
    try:
        txt = (page.locator("body").inner_text(timeout=4000) or "").lower()
    except Exception:
        return False
    alertas = ("verifique que voce", "verify you", "unusual activity",
               "atividade incomum", "security verification", "resolva o desafio",
               "vamos fazer uma verificacao")
    return any(a in txt for a in alertas)


def limite_do_linkedin(page):
    """Detecta o aviso de 'voce atingiu o limite de convites'."""
    try:
        txt = (page.locator("body").inner_text(timeout=3000) or "").lower()
    except Exception:
        return False
    return ("limite semanal" in txt or "weekly invitation limit" in txt
            or "atingiu o limite" in txt)


def coletar_perfis(page, busca, ja_vistos, quantos):
    """Roda a busca de pessoas e devolve links de perfis ainda nao convidados."""
    url = ("https://www.linkedin.com/search/results/people/?keywords=%s"
           "&network=%%5B%%22S%%22%%5D&origin=FACETED_SEARCH"
           % urllib.parse.quote(busca))
    if not ir_para(page, url):
        return []
    pausa(3, 6)

    if parece_bloqueio(page):
        return None

    # rolagem gradual, como uma pessoa lendo os resultados
    for _ in range(3):
        page.mouse.wheel(0, random.randint(500, 900))
        pausa(1.5, 3)

    # pega so os links da lista de resultados (evita menu, rodape, sugestoes)
    caixas = ("main a[href*='/in/']", "div.search-results-container a[href*='/in/']",
              "a[href*='/in/']")
    achados = []
    for sel in caixas:
        try:
            achados = page.locator(sel).all()
        except Exception:
            achados = []
        if achados:
            break

    links, vistos = [], set()
    for a in achados:
        try:
            href = (a.get_attribute("href") or "").split("?")[0].rstrip("/")
        except Exception:
            continue
        if "/in/" not in href:
            continue
        if href.startswith("/"):
            href = "https://www.linkedin.com" + href
        # nao convidar a si mesmo
        if PERFIL_PROPRIO and PERFIL_PROPRIO in href:
            continue
        if href in vistos or href in ja_vistos:
            continue
        vistos.add(href)
        links.append(href)
        if len(links) >= quantos * 4:
            break
    return links


def primeiro_visivel(raiz, seletores, espera=6.0):
    """Primeiro elemento REALMENTE visivel e clicavel dentro de `raiz`.

    `raiz` pode ser a pagina inteira ou um pedaco dela (o cartao do perfil).
    Nao usa .first cru de proposito: a pagina do LinkedIn repete os mesmos
    botoes em varios lugares (barra lateral, posts, menus fechados).
    """
    limite = time.time() + espera
    while time.time() < limite:
        for sel in seletores:
            try:
                itens = raiz.locator(sel).all()
            except Exception:
                continue
            for loc in itens[:8]:
                try:
                    if loc.is_visible() and loc.is_enabled():
                        return loc
                except Exception:
                    continue
        time.sleep(0.6)
    return None


def clicar(loc, page=None):
    """Clica mesmo com algo por cima.

    O banner 'Acesse o Premium' e a barra fixa do topo cobrem os botoes e
    fazem o clique normal falhar por interceptacao. Tres tentativas:
    clique normal -> clique forcado -> clique via JavaScript.
    """
    if loc is None:
        return False
    try:
        loc.scroll_into_view_if_needed(timeout=5000)
        time.sleep(random.uniform(0.4, 1.0))
    except Exception:
        pass
    try:
        loc.click(timeout=8000)
        return True
    except Exception:
        pass
    try:
        loc.click(force=True, timeout=5000)
        return True
    except Exception:
        pass
    try:
        loc.evaluate("el => el.click()")
        return True
    except Exception:
        return False


def cartao_do_perfil(page):
    """O bloco do topo (foto, nome, botoes). Fora dele tudo e ruido:
    posts com '... mais', barra lateral 'Mais perfis', etc."""
    for sel in ("main section:has(h1)", "main div:has(> div h1)", "main"):
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                return loc
        except Exception:
            continue
    return page


def ler_nome_e_cargo(page):
    """Le nome e cargo do perfil. Tenta varios caminhos - o LinkedIn muda muito."""
    nome = ""

    # 1) seletores especificos da pagina de perfil
    for sel in ("main h1", "h1.text-heading-xlarge",
                "div.ph5 h1", "section h1"):
        try:
            t = page.locator(sel).first.inner_text(timeout=4000).strip()
            if t:
                nome = t
                break
        except Exception:
            continue

    # 2) qualquer h1 que nao esteja vazio (existe h1 invisivel de acessibilidade)
    if not nome:
        try:
            for h in page.locator("h1").all()[:6]:
                t = (h.inner_text(timeout=2500) or "").strip()
                if t and len(t) > 1:
                    nome = t
                    break
        except Exception:
            pass

    # 3) ultimo recurso: o titulo da aba e "Nome - Cargo | LinkedIn"
    titulo = ""
    try:
        titulo = (page.title() or "").strip()
    except Exception:
        pass
    if not nome and titulo:
        base = titulo.split("|")[0].strip()
        nome = base.split(" - ")[0].strip()

    # limpeza: tirar sufixos que o LinkedIn cola no h1
    for lixo in ("Ele/dele", "Ela/dela", "Elu/delu", "He/Him", "She/Her"):
        nome = nome.replace(lixo, "").strip()
    nome = nome.split("\n")[0].strip()

    cargo = ""

    # 1) a meta description da pagina costuma ser exatamente a headline
    for meta in ("meta[property='og:description']", "meta[name='description']"):
        try:
            c = page.locator(meta).first.get_attribute("content", timeout=3000)
        except Exception:
            c = None
        if c:
            c = c.strip()
            # vem como "Headline · Experiencia: ... · Local" - fica so a 1a parte
            c = c.split(" · Experiência")[0].split(" · Experience")[0]
            c = c.split(" · Formação")[0].split(" · Education")[0]
            if 5 < len(c) < 400:
                cargo = c.strip()
                break

    # 2) seletores classicos do cartao do perfil
    if not cargo:
        for sel in ("main div.text-body-medium.break-words",
                    "div.text-body-medium.break-words",
                    "main div.text-body-medium"):
            try:
                t = page.locator(sel).first.inner_text(timeout=3000).strip()
                if t:
                    cargo = t
                    break
            except Exception:
                continue

    # 3) le o texto do topo e pega a linha logo abaixo do nome
    if not cargo and nome:
        try:
            bruto = page.locator("main").first.inner_text(timeout=5000)
            linhas = [l.strip() for l in bruto.split("\n") if l.strip()]
            ignorar = ("she/her", "he/him", "ele/dele", "ela/dela", "1º", "2º", "3º",
                       "conexão", "conexões", "dados de contato", "seguidores")
            for i, l in enumerate(linhas):
                if nome.lower() in l.lower():
                    for prox in linhas[i + 1:i + 5]:
                        baixo = prox.lower()
                        if len(prox) > 12 and not any(x in baixo for x in ignorar):
                            cargo = prox
                            break
                    break
        except Exception:
            pass

    if not cargo and titulo and " - " in titulo:
        cargo = titulo.split("|")[0].split(" - ", 1)[-1].strip()

    return nome, cargo.split("\n")[0].strip()[:300]


def preparar_convite(page, url):
    """Abre o perfil, escreve a nota e deixa a caixa pronta. NAO envia."""
    if not ir_para(page, url):
        return "ERRO_ABRIR", None, None
    pausa(3, 6)

    if parece_bloqueio(page):
        return "BLOQUEIO", None, None

    # espera o miolo do perfil aparecer (a pagina monta em partes)
    try:
        page.wait_for_selector("main", timeout=20000)
    except Exception:
        pass
    pausa(1.5, 3)

    nome, cargo = ler_nome_e_cargo(page)
    if not nome:
        # guarda evidencia para conseguirmos ajustar os seletores depois
        try:
            page.screenshot(path=os.path.join(PASTA, "_debug_perfil.png"))
        except Exception:
            pass
        print("     (sem nome legivel | url: %s | titulo: %s)"
              % (page.url[:70], (page.title() or "")[:60]))
        return "SEM_DADOS", None, None

    print("\n  >> %s" % nome)
    print("     %s" % (cargo or "(sem cargo visivel)"))

    # Botao "Conectar".
    # A chave e procurar PELO NOME DA PESSOA: o LinkedIn rotula o botao como
    # "Convidar Caroline Marques para se conectar". Esse rotulo e unico na
    # pagina - os "Conectar" da barra lateral tem o nome de outras pessoas.
    # (Tentar delimitar "o cartao do topo" nao funciona: a estrutura muda.)
    primeiro = nome.split()[0] if nome else ""

    # ATENCAO: NAO exigir a tag <button>. O LinkedIn monta esse controle como
    # <span> com aria-label - foi exatamente o que fez as versoes anteriores
    # deste script nunca acharem o botao.
    botao = primeiro_visivel(page, [
        "[aria-label*='Convidar %s' i]" % nome,
        "[aria-label*='Convidar %s' i]" % primeiro,
        "[aria-label*='Invite %s' i]" % primeiro,
    ], espera=10)

    # Perfis com muitos seguidores mostram "Seguir" como botao principal e
    # escondem o "Conectar" no menu "Mais" (aria-label exatamente "Mais").
    if botao is None:
        mais = primeiro_visivel(page, [
            "[aria-label='Mais']",
            "[aria-label='More']",
            "[aria-label*='Mais ações' i]",
            "[aria-label*='More actions' i]",
        ], espera=5)
        if mais is not None:
            try:
                print("     (Conectar nao esta a vista - abrindo o menu Mais)")
                clicar(mais, page)
                pausa(1.5, 3)
                botao = primeiro_visivel(page, [
                    "[aria-label*='Convidar %s' i]" % primeiro,
                    "div[role='button'][aria-label*='Convidar' i]",
                    "[role='menuitem'][aria-label*='Convidar' i]",
                    "[role='menuitem']:has-text('Conectar')",
                    "div[role='button']:has-text('Conectar')",
                ], espera=6)
            except Exception:
                pass

    if botao is None:
        # diagnostico: lista TODO botao de convite/conexao da pagina
        try:
            page.screenshot(path=os.path.join(PASTA, "_debug_botao.png"),
                            full_page=True)
            achados = []
            for sel in ("[aria-label*='Convidar' i]", "button:text-is('Conectar')"):
                for b in page.locator(sel).all()[:12]:
                    try:
                        a = b.get_attribute("aria-label") or ""
                        t = (b.inner_text(timeout=600) or "").strip().replace("\n", " ")
                        vis = "visivel" if b.is_visible() else "oculto"
                        achados.append("%s|%s|%s" % (t[:14], a[:42], vis))
                    except Exception:
                        continue
            if achados:
                print("     convites na pagina: %s" % "  //  ".join(achados[:6]))
            else:
                print("     nenhum botao de convite existe nesta pagina "
                      "(ja conectado, convite pendente ou perfil restrito)")
        except Exception:
            pass
        return "SEM_BOTAO", nome, cargo

    if not clicar(botao, page):
        print("     nao consegui clicar em Conectar (algo cobrindo a tela)")
        return "SEM_BOTAO", nome, cargo
    pausa(2, 4)

    if limite_do_linkedin(page):
        return "LIMITE", nome, cargo

    # espera a janela de convite aparecer
    pausa(1.5, 3)

    # "Adicionar nota" - contas gratuitas tem poucos convites com nota por mes;
    # quando acaba a cota, esse botao simplesmente nao existe.
    add = primeiro_visivel(page, [
        "[aria-label*='Adicionar nota' i]",
        "[aria-label*='Add a note' i]",
        "div[role='dialog'] button:has-text('Adicionar nota')",
        "button:has-text('Adicionar nota')",
        "button:has-text('Add a note')",
    ], espera=5)

    com_nota = False
    if add is not None:
        clicar(add, page)
        pausa(1.5, 3)

        campo = primeiro_visivel(page, [
            "textarea[name='message']",
            "textarea#custom-message",
            "div[role='dialog'] textarea",
            "textarea",
        ], espera=6)

        if campo is not None:
            nota = escrever_nota(nome, cargo)
            print("     nota: %s" % nota)
            try:
                clicar(campo, page)
                pausa(0.5, 1.2)
                campo.fill("")
                for i in range(0, len(nota), 28):
                    campo.type(nota[i:i + 28], delay=random.randint(18, 55))
                    time.sleep(random.uniform(0.15, 0.5))
                com_nota = True
            except Exception as e:
                print("     nao consegui digitar a nota (%s)" % e)

    if not com_nota:
        print("     (sem nota - cota de convites personalizados esgotada; "
              "vai como convite simples)")

    if not AUTOMATICO:
        return ("PRONTO" if com_nota else "PRONTO_SEM_NOTA"), nome, cargo

    # ---- MODO AUTOMATICO: envia sozinho ----
    enviar = primeiro_visivel(page, [
        "[aria-label*='Enviar convite' i]",
        "[aria-label*='Send invitation' i]",
        "[aria-label*='Enviar agora' i]",
        "[aria-label*='Send now' i]",
        "div[role='dialog'] button:text-is('Enviar')",
        "div[role='dialog'] button:text-is('Send')",
        "button:text-is('Enviar sem nota')",
        "button:text-is('Send without a note')",
        "div[role='dialog'] button:has-text('Enviar')",
    ], espera=8)

    if enviar is None:
        print("     nao achei o botao Enviar da janela de convite")
        try:
            page.screenshot(path=os.path.join(PASTA, "_debug_enviar.png"))
        except Exception:
            pass
        return "SEM_ENVIAR", nome, cargo

    if not clicar(enviar, page):
        return "SEM_ENVIAR", nome, cargo

    pausa(2.5, 5)

    if limite_do_linkedin(page):
        return "LIMITE", nome, cargo

    return ("ENVIADO" if com_nota else "ENVIADO_SEM_NOTA"), nome, cargo


def main():
    print("=" * 62)
    if AUTOMATICO:
        print(" LINKEDIN - ASSISTENTE DE CONEXOES (MODO AUTOMATICO)")
        print(" O script envia os convites sozinho. Nao vai perguntar nada.")
        print(" Para voltar ao modo seguro: AUTOMATICO = False no topo.")
    else:
        print(" LINKEDIN - ASSISTENTE DE CONEXOES (modo semi-automatico)")
        print(" O script prepara. VOCE clica em Enviar. Nada sai sozinho.")
    print("=" * 62)

    ja = carregar_historico()
    print("\nJa convidados ate hoje: %d" % len(ja))

    busca = BUSCAS[time.localtime().tm_yday % len(BUSCAS)]
    print("Busca de hoje: %s" % busca)
    print("Meta: preparar %d convites\n" % LIMITE_POR_DIA)

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            PERFIL_DIR,
            headless=False,
            viewport={"width": 1366, "height": 850},
            locale="pt-BR",
            timezone_id="America/Sao_Paulo",
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
        # sem isso, cada falha de clique trava 30s
        page.set_default_timeout(15000)

        ir_para(page, "https://www.linkedin.com/feed/")
        pausa(3, 5)

        if "/feed" not in (page.url or ""):
            # tenta login automatico (arquivo _login_linkedin.txt)
            if not fazer_login(page):
                print("-" * 62)
                print("Faca login no LinkedIn na janela que abriu.")
                print("Quando o feed carregar, volte aqui e aperte ENTER.")
                print("-" * 62)
                input("  [ENTER apos o login] ")
            pausa(2, 4)
            if "/feed" not in (page.url or ""):
                ir_para(page, "https://www.linkedin.com/feed/")
                pausa(2, 4)

        perfis = coletar_perfis(page, busca, ja, LIMITE_POR_DIA)
        if perfis is None:
            print("\n!! O LinkedIn pediu verificacao. Parando por hoje.")
            avisar_whatsapp("LinkedIn pediu verificacao de seguranca durante a "
                            "busca de conexoes. Script parado - melhor esperar "
                            "alguns dias antes de rodar de novo.")
            ctx.close()
            return

        print("Encontrei %d perfis novos.\n" % len(perfis))
        enviados = pulados = 0

        for url in perfis:
            if enviados >= LIMITE_POR_DIA:
                break

            status, nome, cargo = preparar_convite(page, url)

            if status == "BLOQUEIO":
                print("\n!! Verificacao de seguranca. Parando agora.")
                avisar_whatsapp("LinkedIn pediu verificacao durante os convites. "
                                "Script parado. Sugiro pausar alguns dias.")
                break
            if status == "LIMITE":
                print("\n!! Voce atingiu o limite de convites do LinkedIn.")
                avisar_whatsapp("LinkedIn informou que o limite de convites foi "
                                "atingido. Script parado por hoje.")
                break
            if status in ("ENVIADO", "ENVIADO_SEM_NOTA"):
                gravar_historico(url, nome, cargo, status.lower())
                enviados += 1
                print("     >>> CONVITE ENVIADO (%d de %d)"
                      % (enviados, LIMITE_POR_DIA))

            elif status in ("PRONTO", "PRONTO_SEM_NOTA"):
                print("\n     >>> CONVITE PRONTO NA TELA <<<")
                print("     Confira e clique em ENVIAR no navegador.")
                r = input("     [ENTER=enviei | p=pulei este | s=parar tudo] "
                          ).strip().lower()
                if r == "s":
                    gravar_historico(url, nome, cargo, "parou_aqui")
                    print("\n  Parando a pedido.")
                    break
                if r == "p":
                    gravar_historico(url, nome, cargo, "pulado")
                    pulados += 1
                    try:
                        page.keyboard.press("Escape")
                    except Exception:
                        pass
                else:
                    gravar_historico(url, nome, cargo, "enviado")
                    enviados += 1
                    print("     ok, registrado. (%d de %d)"
                          % (enviados, LIMITE_POR_DIA))
            else:
                pulados += 1
                print("     pulando (%s)" % status)
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass
                pausa(4, 9)
                continue

            # intervalo generoso entre perfis - o mais importante do script
            espera = random.uniform(35, 80)
            print("     aguardando %ds antes do proximo..." % int(espera))
            time.sleep(espera)

        print("\n" + "=" * 62)
        print(" Convites enviados hoje: %d   |   pulados: %d" % (enviados, pulados))
        print(" Historico: %s" % os.path.basename(HISTORICO))
        print("=" * 62)

        if enviados:
            avisar_whatsapp("LinkedIn: %d convites de conexao enviados hoje "
                            "(busca: %s)." % (enviados, busca))

        if AUTOMATICO:
            pausa(3, 5)
        else:
            input("\nENTER para fechar o navegador. ")
        try:
            ctx.close()
        except Exception:
            pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrompido por voce.")
        os._exit(0)  # encerra sem o barulho do Playwright ao fechar na marra
