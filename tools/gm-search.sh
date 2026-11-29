#!/bin/bash
# gm-search.sh - The source book's passages closest in meaning to a question, in a
# campaign made from a book (/import). What the world remembers is in the facts:
# gm-note.sh find --like.

source "$(dirname "$0")/common.sh"

show_usage() {
    cat << EOF
Search the source book (a campaign made from a book: /import)

Usage:
  gm-search.sh "<question>" [-n <count>] [--full]

  -n <count>   how many passages (default: 4)
  --full       each passage in full, not an excerpt

What the world remembers: bash tools/gm-note.sh find --like "<question>"
EOF
}

QUERY=""
COUNT=4
FULL=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        -n)
            COUNT="$2"
            shift 2
            ;;
        --full)
            FULL="--full"
            shift
            ;;
        -h|--help)
            show_usage
            exit 0
            ;;
        *)
            if [ -n "$QUERY" ] || [[ "$1" == -* ]]; then
                error "gm-search.sh: unrecognized argument: $1. A question of several words goes in quotes, as one argument."
                exit 2
            fi
            QUERY="$1"
            shift
            ;;
    esac
done

require_active_campaign

if [ -z "$QUERY" ]; then
    show_usage
    exit 1
fi

CAMPAIGN_DIR=$(bash "$TOOLS_DIR/gm-campaign.sh" path 2>/dev/null)
if [ ! -d "$CAMPAIGN_DIR/vectors" ]; then
    error "This campaign has no book to search (a campaign made from a book: /import). What the world remembers: bash tools/gm-note.sh find --like \"$QUERY\""
    exit 1
fi

OUTPUT=$($PYTHON_CMD "$LIB_DIR/entity_enhancer.py" search "$QUERY" -n "$COUNT" $FULL)
STATUS=$?
echo "$OUTPUT"
CHARS=${#OUTPUT}
log_token_usage "gm-search" "full=${FULL:-no}" "query_chars=${#QUERY}" \
    "book_chars=$CHARS" "book_tokens_est=$(estimate_tokens_from_chars "$CHARS")" "n=$COUNT"
exit $STATUS
