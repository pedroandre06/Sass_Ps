# Segurança e LGPD

Este documento descreve o que o sistema faz. Ele não é parecer jurídico nem garante conformidade sozinho.

## O que está implementado

| Exigência | Como funciona |
| --- | --- |
| Autenticação | Senhas com Argon2, bloqueio após 8 erros, verificação em duas etapas (TOTP), sessões revogáveis, detecção de sessão copiada |
| Criptografia | AES-256-GCM com uma chave por clínica, protegida pela chave mestra |
| Separação de clínicas | Row Level Security no PostgreSQL |
| Prontuário | Só autor e colegas autorizados, senha pedida de novo, bloqueio em 15 minutos, versões preservadas |
| Auditoria | Acessos ao prontuário, inclusive negados, e alterações administrativas. A API não consegue apagar o registro |
| Consentimento | Histórico imutável por canal, com origem e versão do termo. Contato novo exige autorização nova |
| Retenção | Prontuário por no mínimo 5 anos (configurável). Texto de lembretes apagado em 180 dias |
| Direitos do titular | Acesso, correção de contato e download pelo portal. A clínica também exporta |
| Backup | Diário e cifrado, com roteiro de restauração |

## Normas consideradas

- **Resolução CFP 001/2009**, alterada pela 005/2010: registro documental obrigatório e sigiloso, guarda mínima de 5 anos, material de testes separado do prontuário e acesso do paciente ao próprio prontuário. Por isso existe a marcação "material restrito", que não entra na cópia entregue ao paciente.
- **LGPD (Lei 13.709/2018)**: dados de saúde são sensíveis. Em geral, a clínica é controladora e a sua empresa é operadora.
- **Lei 13.787/2018** trata de prontuário de paciente digital, com prazo maior de guarda. Confirme com o CRP e um advogado se ela se aplica a cada clínica. O prazo é configurável até 50 anos.

## O que depende de você antes de vender

1. Revisar com um advogado os termos de uso e a política de privacidade, que são modelos, e completar os dados da empresa.
2. Ter um contrato de operador de dados com as clínicas e com cada fornecedor (hospedagem, e-mail).
3. Nomear um encarregado (DPO) e publicar o contato.
4. Fazer o Relatório de Impacto (RIPD) e um plano de resposta a incidentes.
5. Contratar um teste de invasão independente.
6. Limitar quem acessa o servidor. Quem tem o banco e a chave mestra ao mesmo tempo consegue decifrar os dados.
7. Conferir as regras atuais do CFP e do CRP sobre atendimento online e prontuário.

## Limites conhecidos

- Nome, telefone, e-mail e horários ficam legíveis no banco, porque são usados em buscas e envios. Use disco cifrado no servidor.
- Os registros do prontuário não têm assinatura digital ICP-Brasil.
- O e-mail do cadastro inicial não passa por confirmação.
- Se um profissional sair sem autorizar um colega, ninguém na clínica consegue abrir os registros dele pelo sistema. Combine a guarda antes de desativar o acesso.
- Imagens, laudos e outros arquivos ainda não podem ser anexados ao prontuário.
