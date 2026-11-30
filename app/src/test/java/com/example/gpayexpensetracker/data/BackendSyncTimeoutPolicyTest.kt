package com.example.gpayexpensetracker.data

import java.io.File
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BackendSyncTimeoutPolicyTest {
    @Test
    fun `backend requests do not use timeouts shorter than a Render cold start`() {
        val source = File("src/main/java/com/example/gpayexpensetracker/data/BackendSyncUtility.kt")
            .readText()

        assertTrue(source.contains("private const val BACKEND_CONNECT_TIMEOUT_MS = 30_000"))
        assertTrue(source.contains("private const val BACKEND_READ_TIMEOUT_MS = 30_000"))
        assertFalse("Backend uploads must not time out after five seconds", source.contains("Timeout = 5000"))
        assertFalse("Backend reads must not time out after three seconds", source.contains("Timeout = 3000"))
    }
}
