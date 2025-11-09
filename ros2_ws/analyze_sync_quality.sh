#!/bin/bash
# Analyze sync quality from recorded dataset

DATASET_DIR="/home/koener/Documents/Capstone_Bot/capstone_bot/ros2_ws/dataset"

if [ ! -d "$DATASET_DIR" ]; then
    echo "❌ No dataset directory found"
    exit 1
fi

# Find latest run
LATEST_RUN=$(ls -dt "$DATASET_DIR"/*/ 2>/dev/null | head -1)

if [ -z "$LATEST_RUN" ]; then
    echo "❌ No recording runs found"
    exit 1
fi

RUN_NAME=$(basename "$LATEST_RUN")

echo "=== Sync Quality Analysis ==="
echo "Run: $RUN_NAME"
echo ""

# Count frames
FRAME_COUNT=$(find "$LATEST_RUN" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l)
echo "📊 Total frames: $FRAME_COUNT"
echo ""

# Analyze sync quality from meta.txt files
if [ $FRAME_COUNT -gt 0 ]; then
    echo "🎯 Sync Quality Distribution:"
    grep -h "Sync quality:" "$LATEST_RUN"/*/meta.txt 2>/dev/null | \
        awk '{print $3}' | sort | uniq -c | \
        awk '{printf "  %-15s: %4d frames (%.1f%%)\n", $2, $1, 100*$1/'$FRAME_COUNT'}'
    
    echo ""
    echo "📏 Skew Statistics (milliseconds):"
    
    # Max skew stats
    MAX_SKEWS=$(grep -h "Max skew" "$LATEST_RUN"/*/meta.txt 2>/dev/null | awk '{print $4}')
    if [ -n "$MAX_SKEWS" ]; then
        echo "$MAX_SKEWS" | awk '
            BEGIN {min=999999; max=0; sum=0; count=0}
            {
                val=$1;
                if(val<min) min=val;
                if(val>max) max=val;
                sum+=val;
                count++;
            }
            END {
                if(count>0) {
                    avg=sum/count;
                    printf "  Min: %.2f ms\n", min;
                    printf "  Avg: %.2f ms\n", avg;
                    printf "  Max: %.2f ms\n", max;
                }
            }'
    fi
    
    echo ""
    echo "📈 Skew Distribution:"
    grep -h "Max skew" "$LATEST_RUN"/*/meta.txt 2>/dev/null | \
        awk '{print $4}' | \
        awk '{
            if ($1 < 30) bucket="0-30ms (excellent)";
            else if ($1 < 60) bucket="30-60ms (very good)";
            else if ($1 < 100) bucket="60-100ms (good)";
            else if ($1 < 150) bucket="100-150ms (acceptable)";
            else bucket="150ms+ (loose)";
            count[bucket]++;
        }
        END {
            for (b in count) {
                printf "  %-25s: %4d frames (%.1f%%)\n", b, count[b], 100*count[b]/'$FRAME_COUNT';
            }
        }' | sort
    
    echo ""
    echo "🔍 Sample Frame Details (first 3 frames):"
    for i in 1 2 3; do
        FRAME=$(printf "%06d" $i)
        if [ -f "$LATEST_RUN/$FRAME/meta.txt" ]; then
            echo "  Frame $FRAME:"
            grep -E "(Max skew|Avg skew|Sync quality)" "$LATEST_RUN/$FRAME/meta.txt" | \
                sed 's/^/    /'
        fi
    done
fi

echo ""
echo "=== Recommendations ==="

# Calculate average max skew
AVG_SKEW=$(grep -h "Max skew" "$LATEST_RUN"/*/meta.txt 2>/dev/null | \
    awk '{sum+=$4; count++} END {if(count>0) print sum/count; else print 0}')

if [ $(echo "$AVG_SKEW < 50" | bc -l 2>/dev/null || echo 0) -eq 1 ]; then
    echo "✅ Excellent sync quality! Your current settings are optimal."
elif [ $(echo "$AVG_SKEW < 100" | bc -l 2>/dev/null || echo 0) -eq 1 ]; then
    echo "✅ Good sync quality. Suitable for most ML tasks."
elif [ $(echo "$AVG_SKEW < 150" | bc -l 2>/dev/null || echo 0) -eq 1 ]; then
    echo "⚠️  Acceptable sync, but consider:"
    echo "   - Reducing capture_period_sec (slower capture rate)"
    echo "   - Increasing sync_time_slop slightly"
else
    echo "⚠️  Loose sync detected. To improve:"
    echo "   - Increase sync_time_slop to 0.15 or 0.2"
    echo "   - Reduce capture_period_sec to 0.5 or 1.0"
    echo "   - Check camera framerates are stable (ros2 topic hz)"
fi

echo ""
echo "💡 Quick commands:"
echo "   View config: cat install/stereo_usb_cam_setup/share/stereo_usb_cam_setup/config/bringup_recording_config.yaml"
echo "   Check topics: ros2 topic hz /camera/left/image_raw /camera/camera/color/image_raw"
echo "   Rebuild: colcon build --packages-select stereo_usb_cam_setup"
