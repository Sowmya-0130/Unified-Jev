# Interactive clarification (v2 design)

Status: **design only** — not wired into product code yet.  
Config sources (must stay editable, not hardcoded in code):

- `knowledge/datasets.yaml` — dataset cards  
- `knowledge/glossary.yaml` — term → candidates across datasets  

## Goals

- AURIX can answer from **any** dataset.  
- When a term maps to **multiple different meanings**, ask the user before SQL.  
- When meaning is clear (or already pinned), answer immediately and optionally mention alternatives in one line.

## Retrieval

1. Parse the user question (+ recent chat history).  
2. Planner retrieves candidate **dataset / table.column** hits from `glossary.yaml` + dataset cards (embedding or structured match — implementation detail).  
3. Code validates every option id exists in `datasets.yaml`.  
4. **No regex allowlists of business terms.** Terms come from glossary/data.

## Decision rules

| Situation | Behavior |
|-----------|----------|
| Exactly one dataset/meaning, or question/history names the dataset | Run SQL/docs on that pin. If other *true alternatives* exist, add one line: e.g. “I used Dupont customer stock; there’s also retail product stock — want that?” |
| 2+ alternatives with **different meanings**, nothing disambiguates | **Do not run SQL.** Reply with a short question + up to **5** clickable options (dataset name + what it measures + size). Include **“All of them”** when combining is sensible. |
| Candidates are **copies** of the same meaning (clone family) | Use canonical only; do not offer clones as options. |
| User already pinned a dataset this session | Keep pin for follow-ups until changed in UI. |

## Who decides

- **Planner / Sql_Generator structured output** (JSON), e.g.:

```json
{
  "needs_clarification": true,
  "clarification_question": "Which stock do you mean?",
  "options": [
    {
      "id": "dupont_intellitag",
      "label": "Dupont / Intellitag — customer stock",
      "detail": "Distributor/customer on-hand units · ~18 rows",
      "pin": {"dataset_id": "dupont_intellitag", "preferred_table": "Intellitag_data.Customer_stock"}
    }
  ],
  "allow_all": true
}
```

- Code **only** renders buttons and validates `options[].id` ∈ `datasets.yaml`.  
- No hardcoded term lists in orchestrator.

## UI

- Options as buttons under the assistant message.  
- Click → next user turn contains the choice; session stores `pinned_dataset_id` (+ optional table).  
- Sidebar: **Dataset selector** default **“All datasets”**; choosing one forces pin and skips clarification for that scope.  
- Control to clear pin (“All datasets” again).

## Session memory

- Pin lasts for the chat session.  
- Changing sidebar dataset or clicking “switch context” clears/replaces pin.  
- Clarification not re-asked while pin matches the term’s dataset.

## Worked examples (from live glossary / datasets)

### 1) “What is total stock?”

Candidates (different meanings):

| Option | Dataset | What it measures | Size |
|--------|---------|------------------|------|
| Dupont / Intellitag customer stock | `dupont_intellitag` | Customer/distributor on-hand (`Customer_stock`) | ~18 rows |
| Retail product stock | `retail_store` | SKU `stock_quantity` on `retail.Products` | ~1000 products |
| Mars current stock | `mars_sales` | `Current_Stock` on sales/shelf facts | thousands of rows |
| Demo `dbo.stocks` | `demo_orders_mini` | Sample stock table | 500 rows |

→ Ask with buttons; **no SQL** until pick.  
→ “All of them” only if product later supports multi-dataset merge (optional).

### 2) “What is total sales?” / “total revenue?”

| Option | Dataset | What it measures | Size |
|--------|---------|------------------|------|
| Unified email orders | `unified_email` | `Total_Amount` on orders | 200 orders |
| Mars sales | `mars_sales` | Qty × price / sales measures | 3k+ sales rows |
| ASE client revenue | `ase_commercial` | Monthly client revenue | ~519 |
| FMCG orders | `fmcg` | FMCG order amounts | ~31 |

→ Clarify; do not sum across datasets unless user chooses “All”.

### 3) “How many orders?”

| Option | Dataset | What it measures | Size |
|--------|---------|------------------|------|
| Unified email orders | `unified_email` | `Unified_email.orders` | 200 |
| Dupont email orders | `dupont_intellitag` | `dupoint_email_data.Orders` (canonical) | 20 |
| Intellitag orders (alt) | same dataset, alt table | Same domain clone — **do not list** if treated as copy; use canonical only |
| Demo dbo.orders | `demo_orders_mini` | Tiny demo graph | 100 |
| FMCG orders_info | `fmcg` | FMCG orders | 31 |

→ Offer distinct datasets (Unified vs Dupont vs Demo vs FMCG), not every clone.

## Out of scope for v2 MVP

- Cross-dataset JOINs without explicit “All” / multi-select.  
- Auto-picking by row count alone.  
- Showing empty or `dbo.*` shadow tables.
