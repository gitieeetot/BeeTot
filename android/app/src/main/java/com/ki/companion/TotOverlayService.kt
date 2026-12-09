package com.ki.companion

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.animation.ValueAnimator
import android.graphics.Canvas
import android.graphics.Paint
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.Toast
import android.view.animation.DecelerateInterpolator
import kotlin.math.sin

class TotOverlayService : Service() {
    private lateinit var windowManager: WindowManager
    private lateinit var overlayView: TotBuddyView
    private lateinit var overlayParams: WindowManager.LayoutParams
    private var overlayAttached = false
    private var dockAnimation: ValueAnimator? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_ENABLED, false)
                .apply()
            stopSelf()
            return START_NOT_STICKY
        }
        val requestedActivity = intent
            ?.takeIf { it.action == ACTION_SET_ACTIVITY }
            ?.getStringExtra(EXTRA_ACTIVITY)
            ?.takeIf { it in ACTIVITIES }
        if (requestedActivity != null && ::overlayView.isInitialized && overlayAttached) {
            overlayView.setActivity(requestedActivity)
            return START_STICKY
        }

        if (!Settings.canDrawOverlays(this)) {
            stopSelf()
            return START_NOT_STICKY
        }

        createNotificationChannel()
        val notification = createNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE,
            )
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }

        getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_ENABLED, true)
            .apply()

        if (!::overlayView.isInitialized) {
            showOverlay()
        }
        requestedActivity?.let(overlayView::setActivity)
        return START_STICKY
    }

    private fun showOverlay() {
        windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
        val preferences = getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
        val density = resources.displayMetrics.density
        overlayView = TotBuddyView(this) { openCompanion() }
        overlayParams = WindowManager.LayoutParams(
            (88 * density).toInt(),
            (88 * density).toInt(),
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            android.graphics.PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            val savedCorner = preferences.getString(KEY_DOCKED_CORNER, null)
                ?.takeIf { it in CORNERS }
            val screen = resources.displayMetrics
            x = if (savedCorner?.endsWith("left") == true) {
                -width / 2
            } else if (savedCorner?.endsWith("right") == true) {
                screen.widthPixels - width / 2
            } else {
                preferences.getInt(KEY_X, (16 * density).toInt())
                    .coerceIn(0, (screen.widthPixels - width).coerceAtLeast(0))
            }
            y = if (savedCorner?.startsWith("top") == true) {
                -height / 2
            } else if (savedCorner?.startsWith("bottom") == true) {
                screen.heightPixels - height / 2
            } else {
                preferences.getInt(KEY_Y, (150 * density).toInt())
                    .coerceIn(0, (screen.heightPixels - height).coerceAtLeast(0))
            }
        }
        overlayView.setDockedCorner(preferences.getString(KEY_DOCKED_CORNER, null)?.takeIf { it in CORNERS })
        overlayView.onDragStarted = { dockAnimation?.cancel() }
        overlayView.onPositionChanged = {
            preferences.edit()
                .putInt(KEY_X, overlayParams.x)
                .putInt(KEY_Y, overlayParams.y)
                .putString(KEY_DOCKED_CORNER, overlayView.dockedCorner)
                .apply()
        }
        overlayView.onDragged = { deltaX, deltaY ->
            val bounds = resources.displayMetrics
            overlayParams.x = (overlayParams.x + deltaX).coerceIn(
                -overlayParams.width / 2,
                (bounds.widthPixels - overlayParams.width / 2).coerceAtLeast(0),
            )
            overlayParams.y = (overlayParams.y + deltaY).coerceIn(
                -overlayParams.height / 2,
                (bounds.heightPixels - overlayParams.height / 2).coerceAtLeast(0),
            )
            windowManager.updateViewLayout(overlayView, overlayParams)
        }
        overlayView.onDragFinished = { snapToNearestCorner() }
        windowManager.addView(overlayView, overlayParams)
        overlayAttached = true
    }

    private fun snapToNearestCorner() {
        val screen = resources.displayMetrics
        val halfWidth = overlayParams.width / 2
        val halfHeight = overlayParams.height / 2
        val targets = mapOf(
            "top_left" to (-halfWidth to -halfHeight),
            "top_right" to (screen.widthPixels - halfWidth to -halfHeight),
            "bottom_left" to (-halfWidth to screen.heightPixels - halfHeight),
            "bottom_right" to (screen.widthPixels - halfWidth to screen.heightPixels - halfHeight),
        )
        val nearest = targets.minByOrNull { (_, point) ->
            kotlin.math.hypot((overlayParams.x - point.first).toDouble(), (overlayParams.y - point.second).toDouble())
        } ?: return
        val distance = kotlin.math.hypot(
            (overlayParams.x - nearest.value.first).toDouble(),
            (overlayParams.y - nearest.value.second).toDouble(),
        )
        val threshold = maxOf(overlayParams.width, overlayParams.height) * 1.65
        val shouldDock = distance <= threshold
        val target = if (shouldDock) {
            nearest.value
        } else {
            Pair(
                overlayParams.x.coerceIn(0, (screen.widthPixels - overlayParams.width).coerceAtLeast(0)),
                overlayParams.y.coerceIn(0, (screen.heightPixels - overlayParams.height).coerceAtLeast(0)),
            )
        }
        overlayView.setDockedCorner(if (shouldDock) nearest.key else null)
        dockAnimation?.cancel()
        val startX = overlayParams.x
        val startY = overlayParams.y
        dockAnimation = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 240
            interpolator = DecelerateInterpolator()
            addUpdateListener { animation ->
                val progress = animation.animatedValue as Float
                overlayParams.x = (startX + (target.first - startX) * progress).toInt()
                overlayParams.y = (startY + (target.second - startY) * progress).toInt()
                if (overlayAttached) windowManager.updateViewLayout(overlayView, overlayParams)
            }
            addListener(object : android.animation.AnimatorListenerAdapter() {
                override fun onAnimationEnd(animation: android.animation.Animator) {
                    if (overlayAttached) {
                        preferencesForOverlay().edit()
                            .putInt(KEY_X, overlayParams.x)
                            .putInt(KEY_Y, overlayParams.y)
                            .putString(KEY_DOCKED_CORNER, overlayView.dockedCorner)
                            .apply()
                    }
                }
            })
            start()
        }
    }

    private fun preferencesForOverlay() = getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)

    private fun openCompanion() {
        try {
            startActivity(
                Intent(this, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            )
        } catch (error: ActivityNotFoundException) {
            Toast.makeText(this, "Could not open Tot chat.", Toast.LENGTH_SHORT).show()
        } catch (error: SecurityException) {
            Toast.makeText(this, "Android blocked opening Tot chat.", Toast.LENGTH_SHORT).show()
        }
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Tot floating buddy",
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = "Keeps Tot available as a draggable buddy over your other apps."
        }
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    private fun createNotification(): Notification {
        val openApp = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            },
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val stopTot = PendingIntent.getService(
            this,
            1,
            Intent(this, TotOverlayService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("Tot is with you")
            .setContentText("Drag Tot to a corner to tuck him away. Tap to open Tot.")
            .setContentIntent(openApp)
            .setOngoing(true)
            .addAction(android.R.drawable.ic_menu_close_clear_cancel, "Hide Tot", stopTot)
            .build()
    }

    override fun onDestroy() {
        dockAnimation?.cancel()
        if (::overlayView.isInitialized && overlayAttached) {
            windowManager.removeView(overlayView)
            overlayAttached = false
        }
        if (::overlayView.isInitialized) overlayView.dispose()
        getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_ENABLED, false)
            .apply()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        const val PREFERENCES = "ki_companion"
        const val KEY_ENABLED = "tot_overlay_enabled"
        const val KEY_X = "tot_overlay_x"
        const val KEY_Y = "tot_overlay_y"
        const val KEY_DOCKED_CORNER = "tot_overlay_docked_corner"
        private val CORNERS = setOf("top_left", "top_right", "bottom_left", "bottom_right")
        private val ACTIVITIES = setOf(
            "idle", "listening", "thinking", "speaking", "happy", "curious", "sleepy", "dancing", "synced",
        )
        private const val ACTION_STOP = "com.ki.companion.action.STOP_TOT"
        private const val ACTION_SET_ACTIVITY = "com.ki.companion.action.SET_TOT_ACTIVITY"
        private const val EXTRA_ACTIVITY = "activity"
        private const val CHANNEL_ID = "tot_floating_buddy"
        private const val NOTIFICATION_ID = 7421

        fun start(context: Context) {
            context.startForegroundService(Intent(context, TotOverlayService::class.java))
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, TotOverlayService::class.java))
        }

        fun setActivity(context: Context, activity: String) {
            if (
                activity !in ACTIVITIES ||
                !context.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
                    .getBoolean(KEY_ENABLED, false)
            ) {
                return
            }
            context.startService(
                Intent(context, TotOverlayService::class.java)
                    .setAction(ACTION_SET_ACTIVITY)
                    .putExtra(EXTRA_ACTIVITY, activity),
            )
        }
    }
}

private class TotBuddyView(context: Context, private val onTap: () -> Unit) : View(context) {
    private val density = resources.displayMetrics.density
    private val handler = Handler(Looper.getMainLooper())
    private val beePaint = Paint()
    private val mouthPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFFF0F0F0.toInt() }
    private val hiveRowWidths = intArrayOf(2, 4, 6, 6, 6, 4, 2)
    private val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = 0xFFE0A64B.toInt()
        style = Paint.Style.STROKE
        strokeWidth = 1.5f * density
    }
    private val ringGlowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0x33E0A64B }
    private var downRawX = 0f
    private var downRawY = 0f
    private var lastRawX = 0f
    private var lastRawY = 0f
    private var dragging = false
    private var startedAt = System.currentTimeMillis()
    private var activity = "idle"
    private var activityUntil = 0L
    var dockedCorner: String? = null
        private set
    var onDragStarted: (() -> Unit)? = null
    var onDragged: ((Int, Int) -> Unit)? = null
    var onDragFinished: (() -> Unit)? = null
    var onPositionChanged: (() -> Unit)? = null

    private val animation = object : Runnable {
        override fun run() {
            if ((activity == "happy" || activity == "synced") && System.currentTimeMillis() >= activityUntil) {
                activity = "idle"
            }
            invalidate()
            val active = activity == "listening" || activity == "thinking" ||
                activity == "speaking" || activity == "dancing" ||
                activity == "happy" || activity == "synced"
            handler.postDelayed(this, if (active) 70 else 180)
        }
    }
    init {
        contentDescription = "Tot, fuzzy pixel bee with a hexagonal bee house. Drag to move."
        handler.post(animation)
    }

    fun setActivity(activity: String) {
        this.activity = activity
        activityUntil = when (activity) {
            "happy" -> System.currentTimeMillis() + 1_400
            "synced" -> System.currentTimeMillis() + 2_000
            else -> 0L
        }
        invalidate()
    }

    fun setDockedCorner(corner: String?) {
        dockedCorner = corner
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val savedCanvas = if (dockedCorner != null) canvas.save() else -1
        if (dockedCorner != null) {
            canvas.translate(
                if (dockedCorner!!.endsWith("left")) width / 2f else 0f,
                if (dockedCorner!!.startsWith("top")) height / 2f else 0f,
            )
            canvas.scale(0.5f, 0.5f)
        }
        val now = System.currentTimeMillis()
        val pulse = (0.5 + 0.5 * sin((now - startedAt) / 240.0)).toFloat()
        val unit = minOf(width, height) / 104f
        val artSave = canvas.save()
        canvas.translate((width - 104f * unit) / 2f, (height - 104f * unit) / 2f)
        canvas.scale(unit, unit)

        fun block(x: Float, y: Float, pixelWidth: Float, pixelHeight: Float, color: Int) {
            beePaint.color = color
            canvas.drawRect(x, y, x + pixelWidth, y + pixelHeight, beePaint)
        }

        fun cell(x: Int, y: Int, color: Int, offsetY: Int = 0) {
            block(20f + x * 4f, 20f + y * 4f + offsetY, 4f, 4f, color)
        }

        fun fillCells(left: Int, top: Int, right: Int, bottom: Int, color: Int, offsetY: Int = 0) {
            for (y in top..bottom) {
                for (x in left..right) cell(x, y, color, offsetY)
            }
        }

        val active = activity != "idle" && activity != "sleepy"
        for ((row, count) in hiveRowWidths.withIndex()) {
            val left = 10 + 6 - count
            for (column in 0 until count) {
                val edge = row == 0 || row == hiveRowWidths.lastIndex || column == 0 || column == count - 1
                val color = when {
                    edge -> 0xFF523824.toInt()
                    row < 3 -> 0xFFE9A83B.toInt()
                    else -> 0xFFD58A2E.toInt()
                }
                block((left + column * 2).toFloat(), (10 + row * 2).toFloat(), 2f, 2f, color)
            }
        }
        block(14f, 18f, 4f, 6f, 0xFF493023.toInt())
        block(14f, 18f, 2f, 2f, 0xFFF5C45C.toInt())
        if (active) {
            block(
                16f,
                20f,
                2f,
                2f,
                when (activity) {
                    "listening" -> 0xFFD8A83E.toInt()
                    "synced" -> 0xFFFFE18A.toInt()
                    else -> 0xFFFFD66E.toInt()
                },
            )
        }
        if (activity == "synced") {
            block(18f, 24f, 2f, 2f, 0xFFFFD66E.toInt())
        }

        val wingOffset = if (activity == "sleepy") 0 else if (sin((now - startedAt) / 115.0) > 0) -4 else 0
        fillCells(1, 3, 4, 4, 0xFF624331.toInt(), wingOffset)
        fillCells(2, 2, 4, 3, 0xFFF2D38A.toInt(), wingOffset)
        fillCells(11, 3, 14, 4, 0xFF624331.toInt(), wingOffset)
        fillCells(11, 2, 13, 3, 0xFFF2D38A.toInt(), wingOffset)

        cell(4, 1, 0xFFF2C766.toInt())
        fillCells(5, 1, 6, 1, 0xFFB88935.toInt())
        fillCells(7, 0, 8, 0, 0xFFF2D38A.toInt())
        fillCells(7, 1, 8, 1, 0xFFB88935.toInt())
        fillCells(9, 1, 10, 1, 0xFFB88935.toInt())
        cell(11, 1, 0xFFF2C766.toInt())
        fillCells(4, 2, 11, 2, 0xFFF2C766.toInt())
        fillCells(4, 3, 11, 3, 0xFFB88935.toInt())
        cell(5, 2, 0xFFF2D38A.toInt())
        fillCells(6, 2, 9, 2, 0xFFB74154.toInt())
        cell(10, 2, 0xFFF2D38A.toInt())

        fillCells(5, 4, 10, 4, 0xFF493124.toInt())
        fillCells(4, 5, 11, 5, 0xFF493124.toInt())
        for (y in 6..12) fillCells(3, y, 12, y, 0xFF493124.toInt())
        fillCells(4, 13, 11, 13, 0xFF493124.toInt())
        fillCells(5, 14, 10, 14, 0xFF493124.toInt())
        fillCells(5, 5, 10, 5, 0xFFF5BD45.toInt())
        for (y in 6..12) fillCells(4, y, 11, y, 0xFFF5BD45.toInt())
        fillCells(5, 13, 10, 13, 0xFFF5BD45.toInt())
        fillCells(5, 5, 10, 5, 0xFFFFE18A.toInt())
        fillCells(5, 6, 10, 6, 0xFFFFE18A.toInt())
        fillCells(4, 7, 5, 12, 0xFFD68A2D.toInt())
        fillCells(10, 7, 11, 12, 0xFFD68A2D.toInt())
        for (y in intArrayOf(7, 10, 12)) {
            fillCells(4, y, 5, y, 0xFF493124.toInt())
            fillCells(10, y, 11, y, 0xFF493124.toInt())
        }
        fillCells(5, 7, 6, 10, 0xFF21180C.toInt())
        fillCells(9, 7, 10, 10, 0xFF21180C.toInt())
        cell(6, 8, 0xFFD8A83E.toInt())
        cell(9, 8, 0xFFD8A83E.toInt())
        fillCells(7, 7, 8, 10, 0xFFFFE18A.toInt())
        cell(7, 8, 0xFFEF9B79.toInt())
        cell(8, 8, 0xFFEF9B79.toInt())
        cell(7, 11, 0xFF39291F.toInt())
        cell(8, 11, 0xFF39291F.toInt())
        fillCells(5, 14, 6, 15, 0xFF493124.toInt())
        fillCells(9, 14, 10, 15, 0xFF493124.toInt())
        cell(3, 7, 0xFFFFE18A.toInt())
        cell(12, 7, 0xFFFFE18A.toInt())
        cell(2, 10, 0xFFFFE18A.toInt())
        cell(13, 10, 0xFFFFE18A.toInt())
        cell(3, 12, 0xFFFFE18A.toInt())
        cell(12, 12, 0xFFFFE18A.toInt())

        val eyeY = 52f
        val eyeLeft = 42f
        val eyeRight = 58f
        val thinkingShift = if (activity == "thinking") sin((now - startedAt) / 420.0).toFloat() * 2f else 0f
        val blink = now % 4_300 in 0L..120L
        mouthPaint.color = 0xFF392B24.toInt()
        mouthPaint.style = Paint.Style.FILL
        if (activity == "sleepy") {
            canvas.drawRect(eyeLeft, eyeY, eyeLeft + 6f, eyeY + 2f, mouthPaint)
            canvas.drawRect(eyeRight, eyeY, eyeRight + 6f, eyeY + 2f, mouthPaint)
        } else if (blink) {
            canvas.drawRect(eyeLeft + thinkingShift, eyeY, eyeLeft + thinkingShift + 6f, eyeY + 2f, mouthPaint)
            canvas.drawRect(eyeRight + thinkingShift, eyeY, eyeRight + thinkingShift + 6f, eyeY + 2f, mouthPaint)
        } else {
            canvas.drawRect(eyeLeft + thinkingShift, eyeY - 2f, eyeLeft + thinkingShift + 6f, eyeY + 5f, mouthPaint)
            canvas.drawRect(eyeRight + thinkingShift, eyeY - 2f, eyeRight + thinkingShift + 6f, eyeY + 5f, mouthPaint)
        }
        val mouthX = 50f
        val mouthY = 64f
        when (activity) {
            "speaking" -> {
                val mouthHeight = 3f + pulse * 4f
                canvas.drawRect(mouthX, mouthY, mouthX + 4f, mouthY + mouthHeight, mouthPaint)
            }
            "listening" -> {
                canvas.drawRect(mouthX, mouthY, mouthX + 4f, mouthY + 4f, mouthPaint)
            }
            "curious" -> {
                canvas.drawRect(mouthX, mouthY, mouthX + 3f, mouthY + 3f, mouthPaint)
            }
            "happy" -> {
                canvas.drawRect(mouthX - 2f, mouthY, mouthX + 6f, mouthY + 2f, mouthPaint)
                canvas.drawRect(mouthX, mouthY + 2f, mouthX + 4f, mouthY + 4f, mouthPaint)
            }
            else -> {
                canvas.drawRect(mouthX, mouthY, mouthX + 4f, mouthY + 2f, mouthPaint)
            }
        }
        canvas.restoreToCount(artSave)

        val ringCenterX = width / 2f
        val ringCenterY = height - 9f * density
        val ringColor = when (activity) {
            "listening" -> 0xFFD8A83E.toInt()
            "synced" -> 0xFFFFD66E.toInt()
            else -> 0xFFE0A64B.toInt()
        }
        ringGlowPaint.color = when (activity) {
            "listening" -> 0x33D8A83E
            "synced" -> 0x55FFD66E
            else -> 0x33E0A64B
        }
        ringPaint.color = ringColor
        canvas.drawCircle(ringCenterX, ringCenterY, (4f + pulse * 1.5f) * density, ringGlowPaint)
        canvas.drawCircle(ringCenterX, ringCenterY, 3.2f * density, ringPaint)
        if (savedCanvas >= 0) canvas.restoreToCount(savedCanvas)
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                downRawX = event.rawX
                downRawY = event.rawY
                lastRawX = event.rawX
                lastRawY = event.rawY
                dragging = false
                return true
            }
            MotionEvent.ACTION_MOVE -> {
                val deltaX = event.rawX - lastRawX
                val deltaY = event.rawY - lastRawY
                if (!dragging &&
                    (kotlin.math.abs(event.rawX - downRawX) > 8f * density ||
                        kotlin.math.abs(event.rawY - downRawY) > 8f * density)
                ) {
                    dragging = true
                    onDragStarted?.invoke()
                }
                if (dragging) onDragged?.invoke(deltaX.toInt(), deltaY.toInt())
                lastRawX = event.rawX
                lastRawY = event.rawY
                return true
            }
            MotionEvent.ACTION_UP -> {
                if (dragging) {
                    onPositionChanged?.invoke()
                    onDragFinished?.invoke()
                } else {
                    announceForAccessibility("Opening Tot chat.")
                    performClick()
                    setActivity("happy")
                    onTap()
                }
                return true
            }
            MotionEvent.ACTION_CANCEL -> return true
        }
        return true
    }

    override fun performClick(): Boolean {
        super.performClick()
        return true
    }

    fun dispose() {
        handler.removeCallbacks(animation)
    }
}
