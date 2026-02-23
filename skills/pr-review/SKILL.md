---
name: pr-review
description: Review a GitHub PR by creating a git worktree for the branch, so the user can also browse the code in their IDE
disable-model-invocation: true
context: fork
agent: general-purpose
argument-hint: [pr-number]
---
Review PR #$ARGUMENTS using a dedicated git worktree.

## Step 1: Get PR info
Run `gh pr view $ARGUMENTS --json headRefName,baseRefName,title,body,url` to get the PR details.

## Step 2: Create worktree
Create a worktree for the PR branch so the user can also browse it in their IDE:
```
git fetch origin
git worktree add .claude/worktrees/pr-$ARGUMENTS origin/<headRefName>
```
Tell the user: "Worktree created at `.claude/worktrees/pr-$ARGUMENTS` — you can open this directory in your IDE to browse the code."

## Step 3: Review the code
Working from the worktree directory:
1. Run `gh pr diff $ARGUMENTS` to get the full diff
2. Read changed files for full context
3. Check `gh pr view $ARGUMENTS --comments` for existing review comments

## Review checklist
- **Correctness**: Logic errors, edge cases, off-by-one errors
- **Security**: Injection vulnerabilities, exposed secrets, missing input validation
- **Performance**: N+1 queries, unnecessary loops, memory leaks
- **Readability**: Naming, function decomposition, complexity
- **Test coverage**: Missing tests for new/changed behavior
- **Consistency**: Alignment with existing codebase patterns

## Step 4: Report findings
Organize by priority:
- **Critical** (must fix before merge)
- **Warning** (should fix)
- **Suggestion** (nice to have)

Include file paths and line numbers. Report in Japanese.

## Step 5: Optionally post review
Ask the user if they want to post the review as a GitHub comment via `gh pr review $ARGUMENTS --comment --body "..."`.

NOTE: Do NOT remove the worktree. The user may want to keep it for IDE browsing. Remind them to clean up later with: `git worktree remove .claude/worktrees/pr-$ARGUMENTS`
