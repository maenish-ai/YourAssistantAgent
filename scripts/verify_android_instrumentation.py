"""Require actual named device tests. adb can exit zero for a failed JUnit run."""
import sys

PACKAGE = 'ai.maenish.yourassistant.'
REQUIRED = {
    ('CompanionSourceTest', 'arabicProjectThroughSavedPhoneReceipt'),
    ('CompanionDownloadTest', 'savedArchiveReadBackFromDownloads'),
    ('CompanionDownloadTest', 'changedReviewedContentNeverReachesDestination'),
    ('CompanionDownloadTest', 'interruptedDownloadKeepsDestinationClosed'),
    ('CompanionDownloadTest', 'downloadMatchesListedFile'),
    ('CompanionDesktopTextTest', 'pendingReceiptSurvivesReconnect'),
    ('CompanionDictationTest', 'dictationMatchesDesktopDigest'),
    ('CompanionZipTest', 'zipUploadMatchesDesktopDigest'),
    ('CompanionMessageTest', 'bilingualMessageRoundTrip'),
    ('CompanionPairingTest', 'verifiedPairingReconnectsUntilExplicitDisconnect'),
    ('CompanionLoopbackTest', 'pinnedEventsRecoverAfterDisconnect'),
    ('CompanionNavigationTest', 'unpairedNavigationRestoresSettingsAndCollapsesPairingFields'),
    ('CompanionNavigationTest', 'pairingDraftIsBoundToEndpointAndDiscardedOnRecreation'),
    ('CompanionOfflineTest', 'desktopKeepsLocalDraftAndDisabledCapabilitiesAcrossRecreation'),
    ('CompanionOfflineTest', 'filesRefreshAndParentNavigationStayOffline'),
}


def verify(lines):
    passed = set()
    fields = {}
    running = None
    finished = False
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if finished or line.startswith(('INSTRUMENTATION_FAILED', 'INSTRUMENTATION_ABORTED')):
            raise ValueError('Unexpected instrumentation result')
        if line.startswith('INSTRUMENTATION_STATUS: '):
            key, _, value = line.split(': ', 1)[1].partition('=')
            if key in ('test', 'class'):
                fields[key] = value
        elif line.startswith('INSTRUMENTATION_STATUS_CODE:'):
            code = line.split(':', 1)[1].strip()
            suite = fields.get('class', '')
            method = fields.get('test', '')
            fields.clear()
            if not suite.startswith(PACKAGE) or not method:
                raise ValueError('Missing device test identity')
            identity = (suite[len(PACKAGE):], method)
            if code == '1' and running is None:
                running = identity
            elif code == '0' and running == identity:
                passed.add(identity)
                running = None
            else:
                label = '.'.join(identity) if identity in REQUIRED else 'unknown test'
                raise ValueError('Failed, skipped or incomplete device test ' + label)
        elif line.startswith('INSTRUMENTATION_CODE:'):
            if line != 'INSTRUMENTATION_CODE: -1':
                raise ValueError('Instrumentation did not finish normally')
            finished = True
    if not finished or running or fields or not REQUIRED <= passed:
        raise ValueError('Incomplete Android device coverage')
    return len(passed)


if __name__ == '__main__':
    try:
        print('Passed Android device tests', verify(sys.stdin))
    except ValueError as error:
        sys.exit(f'::error::{error}')
