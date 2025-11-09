#!/bin/bash
# View the dataset structure with examples

DATASET_DIR="/home/koener/Documents/Capstone_Bot/capstone_bot/ros2_ws/dataset"

echo "=== Dataset Recording Structure ==="
echo ""
echo "📁 Base directory: $DATASET_DIR"
echo ""

if [ ! -d "$DATASET_DIR" ]; then
    echo "❌ Dataset directory does not exist yet"
    echo "   Run the recorder to create it."
    exit 0
fi

# Count runs
RUN_COUNT=$(find "$DATASET_DIR" -mindepth 1 -maxdepth 1 -type d | wc -l)
echo "📊 Total recording runs: $RUN_COUNT"
echo ""

if [ $RUN_COUNT -eq 0 ]; then
    echo "No runs recorded yet."
    exit 0
fi

# Show recent runs
echo "🕒 Recent runs (most recent first):"
ls -dt "$DATASET_DIR"/*/ 2>/dev/null | head -5 | while read run_dir; do
    run_name=$(basename "$run_dir")
    frame_count=$(find "$run_dir" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l)
    total_size=$(du -sh "$run_dir" 2>/dev/null | cut -f1)
    echo "  └─ $run_name ($frame_count frames, $total_size)"
done

echo ""

# Pick the most recent run and show details
LATEST_RUN=$(ls -dt "$DATASET_DIR"/*/ 2>/dev/null | head -1)
if [ -n "$LATEST_RUN" ]; then
    RUN_NAME=$(basename "$LATEST_RUN")
    echo "🔍 Latest run details: $RUN_NAME"
    echo ""
    
    # Count frames
    FRAME_COUNT=$(find "$LATEST_RUN" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l)
    echo "   Frames captured: $FRAME_COUNT"
    
    # Show first few frames
    echo "   Frame folders:"
    ls "$LATEST_RUN" 2>/dev/null | head -5 | while read frame; do
        echo "     - $frame/"
    done
    
    if [ $FRAME_COUNT -gt 5 ]; then
        echo "     ... and $((FRAME_COUNT - 5)) more"
    fi
    
    echo ""
    
    # Show contents of first frame
    FIRST_FRAME=$(ls "$LATEST_RUN" 2>/dev/null | head -1)
    if [ -n "$FIRST_FRAME" ]; then
        echo "   Example frame contents ($FIRST_FRAME):"
        ls -lh "$LATEST_RUN/$FIRST_FRAME" 2>/dev/null | tail -n +2 | while read line; do
            echo "     $line"
        done
        
        echo ""
        
        # Show meta.txt if it exists
        if [ -f "$LATEST_RUN/$FIRST_FRAME/meta.txt" ]; then
            echo "   Metadata ($FIRST_FRAME/meta.txt):"
            cat "$LATEST_RUN/$FIRST_FRAME/meta.txt" | while read line; do
                echo "     $line"
            done
        fi
    fi
fi

echo ""
echo "=== Structure Summary ==="
echo "dataset/"
echo "  ├── YYYYMMDD_HHMMSS/    # Run timestamp"
echo "  │   ├── 000001/          # Frame 1"
echo "  │   │   ├── left.jpg"
echo "  │   │   ├── right.jpg"
echo "  │   │   ├── color.jpg"
echo "  │   │   ├── depth.png"
echo "  │   │   └── meta.txt"
echo "  │   ├── 000002/          # Frame 2"
echo "  │   └── ..."
echo "  └── ..."
