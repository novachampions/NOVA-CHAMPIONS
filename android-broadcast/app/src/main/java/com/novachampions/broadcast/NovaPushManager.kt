package com.novachampions.broadcast

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.ActivityCompat
import com.google.firebase.messaging.FirebaseMessaging

object NovaPushManager {

    fun initialize(activity: Activity) {

        if (
            Build.VERSION.SDK_INT >= 33 &&
            ActivityCompat.checkSelfPermission(
                activity,
                Manifest.permission.POST_NOTIFICATIONS
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            ActivityCompat.requestPermissions(
                activity,
                arrayOf(Manifest.permission.POST_NOTIFICATIONS),
                9301
            )
        }

        FirebaseMessaging.getInstance().token
            .addOnSuccessListener { token ->

                activity.getSharedPreferences(
                    "nova_push",
                    Context.MODE_PRIVATE
                ).edit()
                    .putString("fcm_token", token)
                    .apply()

                if (activity is MainActivity) {
                    activity.onFcmTokenReady(token)
                }
            }
    }
}
