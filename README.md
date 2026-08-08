# 🤝 Assistente de networking no LinkedIn

Automação de navegador que encontra perfis relevantes no LinkedIn, lê o cargo de
cada pessoa, **escreve com IA uma nota de convite personalizada** e deixa o
convite pronto na tela — para você conferir e enviar.

Roda no seu computador, com o seu navegador e a sua sessão. Nada de nuvem,
nada de conta de terceiros.

---

## 💡 O problema

Convite de conexão sem nota tem taxa de aceite baixa, e nota genérica
("Olá, vamos nos conectar!") é pior ainda — todo mundo reconhece o texto
padrão. Escrever uma nota boa exige abrir o perfil, ler o que a pessoa faz e
formular algo específico. Cinco minutos por pessoa.

A ideia aqui é automatizar a **pesquisa e a escrita**, que é o trabalho chato,
e deixar o julgamento e o envio com quem tem contexto: você.

---

## 🔄 Como funciona

```mermaid
flowchart TD
    A[🔎 Busca de pessoas<br/>2º grau, por cargo] --> B[Abre o perfil]
    B --> C[Extrai nome e cargo]
    C --> D{Já convidei<br/>antes?}
    D -->|sim| B
    D -->|não| E[🤖 IA escreve a nota<br/>a partir do cargo da pessoa]
    E --> F[Preenche a caixa de convite]
    F --> G{Sua decisão}
    G -->|enviar| H[Registra no histórico]
    G -->|pular| B
    H --> I[⏸️ Pausa aleatória<br/>e vai para o próximo]
```

### A nota que a IA escreve

O modelo recebe o seu resumo profissional e o cargo da pessoa, com regras
duras: no máximo 280 caracteres (o limite do LinkedIn é 300), sem emoji, sem
hashtag, **sem pedir emprego nem indicação** — pedido no primeiro contato afasta.

Exemplo real de saída, para um perfil de recrutamento em tecnologia:

> *"Olá, Rafael. Como você atua com recrutamento focado em Dados e BI, gostaria
> de me conectar para acompanhar suas postagens e visões sobre o mercado. Sou
> analista de dados na área e fico à disposição para trocarmos ideias."*

251 caracteres, específica para o cargo da pessoa, sem cara de modelo pronto.

---

## 🛡️ Decisões de projeto

Automação de navegador é fácil de fazer errado. As escolhas abaixo são o que
separa uma ferramenta utilizável de uma que derruba a sua conta:

| Decisão | Por quê |
|---|---|
| **Roda na sua máquina**, com o seu navegador | Automação saindo de servidor tem IP de datacenter, que é o padrão mais óbvio de detecção |
| **Limite baixo por dia** (padrão: 4) | Volume é o principal sinal de comportamento não humano |
| **Pausas aleatórias** de 35 a 80 segundos entre perfis | Intervalo constante é assinatura de robô |
| **Digitação em blocos** com atraso irregular | Nota colada de uma vez não parece digitada por gente |
| **Parada automática** se aparecer captcha ou verificação | Insistir depois de um alerta é o caminho mais rápido para a restrição |
| **Histórico em CSV** | Nunca convida a mesma pessoa duas vezes |
| **Confirmação humana** antes de enviar | Você vê a nota antes de ela sair |

### O detalhe técnico mais interessante

O botão "Conectar" do LinkedIn **não é um `<button>`** — é uma tag `<a>` com um
rótulo de acessibilidade. E a mesma página tem vários "Conectar" (a barra
lateral de perfis sugeridos), a maioria fora da tela.

A solução foi ancorar a busca **no nome da pessoa**, não na posição da página:

```python
# o rótulo é único no documento: "Convidar Fulano de Tal para se conectar"
seletores = [
    "[aria-label*='Convidar %s' i]" % nome_completo,
    "[aria-label*='Convidar %s' i]" % primeiro_nome,
]
```

Além disso, o clique tem três estratégias em cascata — normal, forçado e via
JavaScript — porque banners flutuantes do próprio LinkedIn interceptam o clique
comum.

---

## 🚀 Como usar

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium

# a chave da IA vem do ambiente, nunca do código
set GEMINI_API_KEY=sua_chave        # Windows
export GEMINI_API_KEY=sua_chave     # Linux/Mac

python conexoes.py
```

Na primeira execução, faça login no LinkedIn na janela que abrir — a sessão
fica salva e não é pedida de novo.

Antes de rodar, edite o topo do arquivo: `MEU_PERFIL` (quem é você, entra na
nota), `BUSCAS` (que perfis procurar) e `LIMITE_POR_DIA`.

### Modos

- `AUTOMATICO = False` — o script prepara e **você** clica em enviar
- `AUTOMATICO = True` — envia sozinho, respeitando o limite diário

---

## ⚖️ Antes de usar

O LinkedIn **não permite automação de convites** nos termos de uso, e contas
com comportamento automatizado podem ser restringidas. Este projeto existe como
estudo de automação de navegador e integração com IA; quem usar assume o risco
da própria conta. Os limites conservadores do código são deliberados — não os
aumente achando que "quanto mais, melhor".

---

## 🛠️ Tecnologias

`Python` · `Playwright` · `LLM (Gemini)` · `CSV`

## 📄 Licença

MIT

---

## 📬 Contato

Dúvidas sobre o projeto ou quer trocar ideia sobre automação?

**WhatsApp:** [+55 11 97876-4856](https://wa.me/5511978764856)
**LinkedIn:** [joaomarcossilva-](https://www.linkedin.com/in/joaomarcossilva-/)

<sub>Feito por **João Marcos Botelho** — Analista de Dados e Automação</sub>
