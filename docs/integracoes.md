# Integrações

Sem credenciais, o sistema funciona e mostra na tela o que falta configurar. Os webhooks exigem um endereço público com HTTPS.

## E-mail (dono da plataforma)

Qualquer SMTP serve: Amazon SES, Brevo, Mailgun, Google Workspace. Preencha `SMTP_*` no `.env` e configure SPF, DKIM e DMARC no domínio, ou os lembretes caem no spam. Sem SMTP, os convites aparecem na tela como link para copiar.

## WhatsApp (cada clínica)

1. Em developers.facebook.com, crie um aplicativo do tipo Empresa e adicione o produto WhatsApp.
2. Cadastre o número. Ele não pode estar em uso no aplicativo comum do WhatsApp, a menos que a Meta ofereça a coexistência para a conta.
3. Crie um usuário do sistema no Gerenciador de Negócios e gere um token permanente com `whatsapp_business_messaging` e `whatsapp_business_management`.
4. No Alento, abra **Configurações > Integrações > WhatsApp Business** e preencha os cinco campos.
5. Na Meta, cadastre o endereço do webhook mostrado na tela, com o mesmo token de verificação, e assine `messages` e `message_template_status_update`.
6. Em **Lembretes**, salve o texto e clique em **Enviar para aprovação**. O envio começa depois que a Meta aprovar.

Lembretes iniciados pela empresa só saem por modelos aprovados e têm custo por mensagem, cobrado pela Meta. Mudar o texto exige nova aprovação. Se o paciente responder SAIR ou PARAR, a autorização é retirada sozinha.

## Mercado Pago e Stripe, sessões (cada clínica)

O dinheiro vai direto para a conta da clínica.

**Mercado Pago:** em Suas integrações, crie um aplicativo com Checkout Pro, copie o access token de produção, abra Webhooks, cadastre o endereço mostrado no Alento com o evento **Pagamentos** e copie a assinatura secreta.

**Stripe:** copie a chave secreta e crie um webhook com o endereço mostrado, para os eventos `checkout.session.completed`, `checkout.session.async_payment_succeeded` e `charge.refunded`. Copie o segredo de assinatura.

O pagamento só é confirmado se a assinatura do webhook for válida e o valor for igual ao cobrado. Valor diferente ou pagamento em dobro vira um aviso, sem baixa automática.

## Assinaturas do SaaS (dono da plataforma)

**Stripe:** crie um produto por plano com preço mensal em BRL e preencha `PLATFORM_STRIPE_*`. Webhook: `https://SEU_DOMINIO/api/webhooks/platform/stripe`, eventos `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid` e `invoice.payment_failed`.

**Mercado Pago:** use o access token de um aplicativo de Assinaturas em `PLATFORM_MP_*`. Webhook: `https://SEU_DOMINIO/api/webhooks/platform/mercadopago`, com os eventos de Planos e assinaturas.

Você pode vender antes disso: no painel da plataforma, mude a clínica para **Ativa** e defina a validade. Ao mudar o preço de um plano, atualize também o preço na Stripe. Quem já assina mantém o valor antigo até trocar de plano.

## Google Calendar (cada profissional)

No Google Cloud, ative a Google Calendar API, configure a tela de consentimento e crie um cliente OAuth do tipo aplicativo web com o retorno `https://SEU_DOMINIO/api/integrations/google/callback`. Preencha `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET`. Para uso por terceiros, o Google exige a verificação do aplicativo.

A cópia é de mão única, do Alento para o Google, e não leva o nome do paciente.

## Antes de ligar para clientes

As integrações foram testadas com respostas simuladas dos provedores. Faça um teste completo com as contas de teste de cada um: pagar, reembolsar, falhar um cartão, enviar e responder um lembrete.
