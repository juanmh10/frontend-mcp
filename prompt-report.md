# MCP Test Run Report Prompt

## Prompt Template

```
Generate a comprehensive report.md file in the project root documenting this MCP-assisted session. 

The report MUST include all of the following sections:

---

# MCP Session Report

## 📋 Executive Summary
- **Date/Time**: [Current timestamp]
- **Project Name**: [Name of the project worked on]
- **Task Description**: [Brief description of what was accomplished]
- **Overall Success**: [Yes/No/Partial - with brief explanation]

---

## 🛠️ MCP Tools Usage

### Tools Called
For each tool used, document:

| Tool Name | Times Called | Success Rate | Avg Response Time |
|-----------|--------------|--------------|-------------------|
| `frontend_contract_get` | X | X% | Xms |
| `frontend_contract_validate_and_patch` | X | X% | Xms |
| `frontend_docs_update` | X | X% | Xms |
| `gemini_image_generate` | X | X% | Xms |

### Tool Call Details
For each significant tool call:
1. **Purpose**: Why was this tool called?
2. **Input Summary**: Key arguments passed
3. **Output Summary**: What was returned
4. **Impact**: How did this affect the task?

### Tools NOT Used
- List any tools that were available but not called
- Explain why they weren't needed or why they could have been useful

---

## 📊 Performance Metrics

### Token Usage
| Metric | Count |
|--------|-------|
| Input Tokens | X |
| Output Tokens | X |
| Total Tokens | X |
| Tool Call Tokens (estimated) | X |

### Timing Analysis
| Phase | Duration |
|-------|----------|
| Initial Planning | Xms |
| MCP Tool Calls (total) | Xms |
| Code Generation | Xms |
| Validation/Testing | Xms |
| Total Session Time | Xms |

### Efficiency Notes
- Were there redundant tool calls?
- Could fewer calls have achieved the same result?
- Any bottlenecks identified?

---

## 🏗️ Stack & Architecture

### Technology Stack Used
- **Frontend Framework**: [React/Next.js/Vite/etc.]
- **Styling**: [Tailwind/CSS/etc. + version]
- **TypeScript**: [Yes/No + strict mode?]
- **Build Tool**: [Vite/Webpack/etc.]

### Contract Compliance
- **Section IDs Implemented**: [List IDs used: lp-root, lp-hero, etc.]
- **Design Tokens Used**: [Colors, spacing, typography from contract]
- **Accessibility Checks**: [ARIA labels, heading order, etc.]

### Files Created/Modified
| File | Action | Lines Changed |
|------|--------|---------------|
| path/to/file.tsx | Created | +150 |
| path/to/style.css | Modified | +50, -10 |

---

## 🎨 Design Implementation

### Visual Elements
- **Color Palette**: [Primary, secondary, accent colors used]
- **Typography**: [Fonts used - should NOT be Inter per contract]
- **Layout Patterns**: [Hero, features grid, testimonials, etc.]

### Images Generated (if any)
| Image | Model Used | Prompt Summary | Output Path |
|-------|------------|----------------|-------------|
| hero-bg.png | gemini-2.5-flash | "..." | /public/images/ |

### Design Token Compliance
- [ ] No arbitrary hex colors (all from tokens)
- [ ] Consistent spacing using scale
- [ ] Typography follows contract hierarchy
- [ ] Dark/light theme support

---

## 🔄 MCP Interaction Analysis

### Session Flow
```mermaid
sequenceDiagram
    participant Model
    participant MCP
    participant Tools
    
    Model->>MCP: initialize
    MCP-->>Model: capabilities
    Model->>MCP: tools/list
    MCP-->>Model: [4 tools]
    Model->>MCP: tools/call (frontend_contract_get)
    MCP-->>Model: contract JSON
    ... [continue flow]
```

### Decision Points
Document key moments where MCP data influenced decisions:
1. **Contract Retrieved**: How did the contract shape the implementation?
2. **Validation Results**: Did validation catch issues? Were they fixed?
3. **Image Generation**: How did generated assets integrate?

### Error Handling
- Any `isError: true` responses received?
- How were errors recovered from?
- Any retry attempts?

---

## 💡 MCP Impact on Inference

### Positive Impacts
- **Consistency**: Did the contract ensure design consistency?
- **Automation**: What tasks were automated vs manual?
- **Quality**: Did validation catch issues early?
- **Speed**: Did having tools reduce iteration cycles?

### Challenges Encountered
- Any tool limitations discovered?
- Missing features that would have helped?
- Unexpected behaviors?

### Recommendations
Based on this session, suggest improvements for:
1. **MCP Server**: Tool enhancements, new tools needed
2. **Contract**: Missing rules or patterns
3. **Workflow**: Better ways to use the tools

---

## 📝 Code Quality Assessment

### Patterns Followed
- [ ] TypeScript strict mode compliance
- [ ] Component structure per contract
- [ ] Proper ID naming convention
- [ ] Accessible markup

### Potential Issues
- Any anti-patterns detected?
- Technical debt introduced?
- Missing tests?

---

## 🎯 Final Verdict

### Success Criteria Met
| Criteria | Status | Notes |
|----------|--------|-------|
| Task completed | ✅/❌ | |
| Contract compliant | ✅/❌ | |
| Accessible | ✅/❌ | |
| Performant | ✅/❌ | |
| Maintainable | ✅/❌ | |

### Next Steps
1. [Immediate follow-up actions]
2. [Future improvements]
3. [Documentation updates needed]

---

## 📎 Appendix

### Raw Tool Responses (Summary)
<details>
<summary>frontend_contract_get response</summary>

```json
// Paste relevant excerpt
```
</details>

### Session Metadata
- **MCP Server Version**: 0.1.0
- **Protocol Version**: 2024-11-05
- **Client**: [Gemini CLI / CodexCLI / Other]

---

*Report generated automatically after MCP-assisted development session*
```

---

## Usage Instructions

1. **Before Starting**: Ensure MCP server is running and connected
2. **During Session**: Take note of tool calls and their results
3. **After Completion**: Paste this prompt and let the model generate the report
4. **Review**: Verify accuracy of metrics and observations
5. **Save**: The model will create `report.md` in project root

## Notes

- The model should fill in all `[brackets]` with actual data
- Metrics marked with `X` should be replaced with real numbers
- Diagrams (mermaid) should reflect actual call flow
- Be honest about failures and challenges - they help improve the system
