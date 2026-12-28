# Interface

Telas em Next.js com Tailwind CSS 4. Os tokens de cor e fonte ficam em `frontend/app/globals.css`, e os componentes básicos em `frontend/components/ui.tsx`.

## Três contextos visuais

A base (`@theme`) usa Figtree e Bricolage Grotesque. Duas classes trocam as variáveis só dentro da sua área:

| Área | Classe | Fonte | Onde é aplicada |
| --- | --- | --- | --- |
| Acesso (entrar, criar conta, recuperar e definir senha, portal/entrar) | `.auth` | Plus Jakarta Sans | `AuthPage`, em `components/auth.tsx` |
| Área do consultório | `.app` | Inter | `Shell`, em `components/shell.tsx` |
| Demais (página inicial, termos, portal logado, plataforma) | nenhuma | Figtree e Bricolage | tema base |

As duas classes usam `--color-brand: #165265`; o tema base usa `#1c5d73`. As fontes são instaladas por `@fontsource-variable` e importadas em `app/layout.tsx`. Elas não podem vir de CDN, porque a CSP de `next.config.ts` só aceita recursos do próprio endereço.

## Telas de acesso

`AuthPage` recebe `title`, `text`, `children` e `footer`. Em telas largas, mostra o painel institucional à esquerda e o cartão do formulário à direita; em telas estreitas, um sobre o outro, sem a lista de destaques no celular.

Os ajustes de campos e botões do cartão ficam em `.auth-card`, para não alterar `Input` e `Button` no resto do sistema.

## Área do consultório

`Shell` contém o menu lateral (gaveta no celular), a busca de pacientes, os avisos e o aviso de plano. `Ctrl+K` (ou `Cmd+K`) foca a busca.

### Painel (`app/(app)/painel/page.tsx`)

Os dados vêm de `GET /api/dashboard`, atualizado a cada 60 segundos. Em ordem:

1. Data, quantidade de sessões do dia e **Agendar sessão**.
2. Linha do tempo do dia (`DayLine`), se houver sessões.
3. Sessões passadas sem marcação, com **Revisar agora**.
4. Cartões de sessões no mês, financeiro e pacientes.
5. Próximas sessões e faturamento dos últimos 6 meses.
6. Pagamentos, sessões e pacientes novos por mês (12 meses).

Quando a API não envia `finance` (recepção), o cartão financeiro e os gráficos de valores não aparecem.

### Modo privacidade

O botão aparece na barra superior só em `/painel`. Ele acrescenta `.privacy` ao contêiner do `Shell`, que desfoca os elementos com a classe `.sensitive`. Ao incluir um nome de paciente ou um valor no painel, marque com essa classe.

É um recurso apenas visual, contra olhares de quem está ao lado:

- Não cobre a janela de detalhes da sessão nem as outras telas.
- O nome completo ainda aparece na dica ao passar o mouse sobre a linha do tempo.
- O estado não é salvo: ao recarregar a página, volta ao normal.

## Demonstração estática

`demo/index.html` é um protótipo do painel, sem login, com dados inventados. Não usa a API nem o código do frontend, carrega Tailwind e fontes de CDN e não acompanha as mudanças do sistema.
