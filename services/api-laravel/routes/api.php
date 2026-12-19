<?php

declare(strict_types=1);

use App\Http\Controllers\QueryStreamController;
use Illuminate\Support\Facades\Route;

/*
|--------------------------------------------------------------------------
| SovereignDoc RAG — Reference Laravel 13 Route Blueprint
|--------------------------------------------------------------------------
| Security invariants:
| - Zero unauthenticated write endpoints.
| - Login route enforces sliding-window throttling (email + IP).
| - Every document, search, download, and RAG route enforces auth + active
|   account + ClearancePolicy pre-filtering.
| - Admin routes enforce explicit role middleware ('admin').
| - Private chat histories are scoped strictly to authenticated user_id.
*/

Route::prefix('auth')->group(function (): void {
    Route::post('/login', 'AuthController@login')->middleware('throttle:login');
    Route::post('/logout', 'AuthController@logout')->middleware('auth:sanctum');
    Route::get('/me', 'AuthController@me')->middleware(['auth:sanctum', 'active']);
});

Route::middleware(['auth:sanctum', 'active'])->group(function (): void {
    Route::post('/auth/password', 'AuthController@changePassword');
    Route::get('/status', 'StatusController');

    // Read & Search controlled vault (filtered server-side by ClearancePolicy)
    Route::get('/documents', 'DocumentController@index');
    Route::get('/documents/search', 'DocumentController@search');
    Route::get('/documents/{document}', 'DocumentController@show');
    Route::get('/documents/{document}/download', 'DocumentController@downloadWatermarked');

    // Private RAG Q&A + live SSE streaming + old-vs-new policy comparison
    Route::get('/queries', 'QueryController@index');
    Route::post('/queries/stream', [QueryStreamController::class, 'stream']);
    Route::post('/queries/compare', 'QueryController@compare');
    Route::post('/queries/{query}/pin', 'QueryController@togglePin');
    Route::get('/queries/{query}/export-docx', 'QueryController@exportDocx');
    Route::delete('/queries/{query}', 'QueryController@destroy');

    // Private Draft Compliance Checker
    Route::get('/compliance', 'ComplianceController@index');
    Route::post('/compliance/check', 'ComplianceController@check');
    Route::delete('/compliance/{review}', 'ComplianceController@destroy');

    // Admin-Only Vault & User Governance (never grants access to private user chats)
    Route::middleware('admin')->group(function (): void {
        Route::post('/documents', 'DocumentController@store');
        Route::patch('/documents/{document}', 'DocumentController@update');
        Route::post('/documents/{document}/reindex', 'DocumentController@reindex');
        Route::delete('/documents/{document}', 'DocumentController@destroy');

        Route::get('/admin/analytics', 'AdminAnalyticsController@index');
        Route::get('/admin/audit-logs', 'AdminAnalyticsController@auditLogs');
        Route::get('/users', 'UserController@index');
        Route::post('/users', 'UserController@store');
        Route::patch('/users/{user}', 'UserController@update');
        Route::delete('/users/{user}', 'UserController@destroy');
    });
});
