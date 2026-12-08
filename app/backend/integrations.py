"""Local simulated delivery/reconciliation seam. No BSP connector or network I/O.

It records delivery of an already issued, explicitly simulated action. It does
not authorize, issue, close, or change the source action. Unknown outcomes must
be reconciled with the same payload/key before any further attempt.
"""
from .core import DomainError, digest, require, uid, utc_now
from . import service

MAX_ATTEMPTS = 3


def _access(actor, institution_id):
    current = service.IDENTITIES.get(actor.get('id'))
    require(current and current['role'] == 'officer', 403, 'FORBIDDEN', 'The current officer prepares simulated delivery.')
    service.authorize(current, institution_id)
    return current


def prepare_action_delivery(store, actor, action_id, expected_revision):
    action = store.get('Action', action_id)
    require(action, 404, 'NOT_FOUND', 'Action unavailable.')
    actor = _access(actor, action['institutionId'])
    require(action['revision'] == expected_revision, 412, 'STALE_RESOURCE', 'Review the current action before preparing delivery.')
    require(action.get('issuedAt') and action.get('issuance', {}).get('mode') == 'simulated', 409,
            'INVALID_TRANSITION', 'Only an already issued simulated action can use this demo connector.')
    payload = {'actionId': action_id, 'actionRevision': action['revision'],
               'institutionId': action['institutionId'], 'termsHash': action['termsHash'],
               'dispatchReference': action['issuance'].get('dispatchReference'), 'mode': 'simulated'}
    payload_hash = digest(payload)
    delivery_id = 'DEMO-DELIVERY-' + payload_hash[:24]
    with store.transaction():
        require(store.get('Action', action_id)['revision'] == expected_revision, 412,
                'STALE_RESOURCE', 'The source action changed before delivery preparation.')
        prior = store.get('IntegrationDelivery', delivery_id)
        if prior:
            return prior
        delivery = store.create('IntegrationDelivery', delivery_id, action['institutionId'],
                                {'payload': payload, 'payloadHash': payload_hash,
                                 'idempotencyKey': delivery_id, 'status': 'pending',
                                 'attempts': 0, 'simulated': True, 'createdBy': actor['id']})
        store.audit(actor, 'integration.prepared', 'IntegrationDelivery', delivery_id, action['institutionId'])
        store.outbox('demo.integration.delivery', delivery_id, action['institutionId'], {'deliveryId': delivery_id})
        return delivery


class SimulatedConnector:
    """A durable local sink, intentionally separate from the source action."""
    simulated = True

    def deliver(self, store, delivery, outcome='acknowledged'):
        require(outcome in {'acknowledged', 'unavailable', 'lost_acknowledgment'}, 422, 'INVALID_OUTCOME', 'Choose a supported demo outcome.')
        if outcome == 'unavailable':
            raise DomainError(503, 'CONNECTOR_UNAVAILABLE', 'Simulated connector unavailable; no destination record created.')
        receipt_id = 'DEMO-RECEIPT-' + delivery['payloadHash'][:24]
        with store.transaction():
            record = store.get('DemoConnectorRecord', receipt_id)
            if not record:
                record = store.create('DemoConnectorRecord', receipt_id, delivery['institutionId'],
                                      {'payloadHash': delivery['payloadHash'],
                                       'idempotencyKey': delivery['idempotencyKey'],
                                       'reference': 'SIMULATED-ACK-' + delivery['payloadHash'][:12],
                                       'officialReference': False}, immutable=True)
            require(record['payloadHash'] == delivery['payloadHash'], 409, 'IDEMPOTENCY_MISMATCH', 'Destination payload differs.')
        if outcome == 'lost_acknowledgment':
            raise DomainError(504, 'DELIVERY_OUTCOME_UNKNOWN', 'Simulated acknowledgment lost; reconcile the original key.')
        return record

    def lookup(self, store, delivery):
        return store.get('DemoConnectorRecord', 'DEMO-RECEIPT-' + delivery['payloadHash'][:24])


def dispatch(store, actor, delivery_id, expected_revision, connector=None, outcome='acknowledged'):
    delivery = store.get('IntegrationDelivery', delivery_id)
    require(delivery, 404, 'NOT_FOUND', 'Delivery unavailable.')
    actor = _access(actor, delivery['institutionId'])
    require(connector is not None and getattr(connector, 'simulated', False), 503, 'INTEGRATION_NOT_CONFIGURED',
            'No approved external connector is configured; select the explicit local simulator for this demonstration.')
    with store.transaction():
        delivery = store.get('IntegrationDelivery', delivery_id)
        require(delivery['revision'] == expected_revision, 412, 'STALE_RESOURCE', 'Delivery changed; inspect its status.')
        require(delivery['status'] in {'pending', 'retryable_failure'}, 409, 'RECONCILIATION_REQUIRED', 'Reconcile unknown outcomes before retrying.')
        require(delivery['attempts'] < MAX_ATTEMPTS, 409, 'RETRY_LIMIT', 'The demo retry budget is exhausted.')
        delivery = store.save('IntegrationDelivery', delivery_id, {**delivery, 'status': 'sending', 'attempts': delivery['attempts'] + 1})
    # Destination interaction is outside the source transaction.
    try:
        receipt = connector.deliver(store, delivery, outcome)
        patch = {'status': 'acknowledged', 'reference': receipt['reference'], 'errorCode': None}
    except DomainError as exc:
        patch = {'status': 'retryable_failure' if exc.code == 'CONNECTOR_UNAVAILABLE' else 'unknown', 'errorCode': exc.code}
    except Exception:
        patch = {'status': 'unknown', 'errorCode': 'DELIVERY_OUTCOME_UNKNOWN'}
    actor = _access(actor, delivery['institutionId'])
    with store.transaction():
        current = store.get('IntegrationDelivery', delivery_id)
        # Reconciliation may have completed while the destination interaction
        # was in flight. Retain that newer decision and record the late result
        # separately instead of regressing an acknowledged delivery.
        superseded = current['revision'] != delivery['revision'] or current['status'] != 'sending'
        result = current if superseded else store.save(
            'IntegrationDelivery', delivery_id, {**current, **patch, 'updatedAt': utc_now()})
        store.create('IntegrationAttempt', uid('DEMO-ATTEMPT'), delivery['institutionId'],
                     {'deliveryId': delivery_id, 'payloadHash': delivery['payloadHash'],
                      'attempt': delivery['attempts'], **patch, 'simulated': True,
                      'superseded': superseded}, immutable=True)
        store.audit(actor, 'integration.result_superseded' if superseded else 'integration.' + patch['status'],
                    'IntegrationDelivery', delivery_id, delivery['institutionId'],
                    details={**patch, 'superseded': superseded, 'claimedRevision': delivery['revision']})
        return result


def reconcile(store, actor, delivery_id, expected_revision, connector):
    delivery = store.get('IntegrationDelivery', delivery_id)
    require(delivery, 404, 'NOT_FOUND', 'Delivery unavailable.')
    actor = _access(actor, delivery['institutionId'])
    require(connector is not None and getattr(connector, 'simulated', False), 503, 'INTEGRATION_NOT_CONFIGURED', 'Only the explicit local simulator is available.')
    record = connector.lookup(store, delivery)
    with store.transaction():
        delivery = store.get('IntegrationDelivery', delivery_id)
        require(delivery['revision'] == expected_revision, 412, 'STALE_RESOURCE', 'Delivery changed; inspect before reconciliation.')
        require(delivery['status'] in {'unknown', 'sending'}, 409, 'INVALID_TRANSITION', 'Only uncertain delivery needs reconciliation.')
        require(not record or record['payloadHash'] == delivery['payloadHash'], 409, 'IDEMPOTENCY_MISMATCH', 'Destination content differs; investigate.')
        result = store.save('IntegrationDelivery', delivery_id, {**delivery,
                            'status': 'acknowledged' if record else 'retryable_failure',
                            'reference': record['reference'] if record else None,
                            'errorCode': None, 'reconciledAt': utc_now()})
        store.audit(actor, 'integration.reconciled', 'IntegrationDelivery', delivery_id, delivery['institutionId'],
                    details={'status': result['status'], 'payloadHash': delivery['payloadHash']})
        return result
