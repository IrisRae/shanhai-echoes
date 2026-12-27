using System.Collections;
using UnityEngine;
using UnityEngine.XR;
using UnityEngine.XR.Management;

public sealed class HeadsetWalk : MonoBehaviour
{
    public LandscapeTour tour;
    private XRManagerSettings manager;
    private bool started, turning, clicked, timing;

    private IEnumerator Start()
    {
        if (System.Array.IndexOf(System.Environment.GetCommandLineArgs(), "--vr") < 0)
            yield break;
        manager = XRGeneralSettings.Instance ? XRGeneralSettings.Instance.Manager : null;
        if (!manager) yield break;
        yield return manager.InitializeLoader();
        if (!manager.activeLoader)
        {
            Debug.LogWarning("Headset unavailable; desktop locomotion remains active.");
            yield break;
        }
        manager.StartSubsystems();
        started = true;
        tour.HeadsetActive = true;
    }

    private void LateUpdate()
    {
        if (!started) return;
        var head = InputDevices.GetDeviceAtXRNode(XRNode.Head);
        if (!head.isValid) return;
        if (head.TryGetFeatureValue(CommonUsages.deviceRotation, out Quaternion rotation))
            tour.view.transform.localRotation = rotation;
        if (head.TryGetFeatureValue(CommonUsages.devicePosition, out Vector3 position))
            tour.view.transform.localPosition = position + Vector3.up * (position.y < 0.65f ? 1.65f : 0);
        var left = InputDevices.GetDeviceAtXRNode(XRNode.LeftHand);
        var right = InputDevices.GetDeviceAtXRNode(XRNode.RightHand);
        if (left.TryGetFeatureValue(CommonUsages.primary2DAxis, out Vector2 move))
            tour.HeadsetMove(move);
        if (right.TryGetFeatureValue(CommonUsages.primary2DAxis, out Vector2 axis))
        {
            if (!turning && Mathf.Abs(axis.x) > 0.75f) transform.Rotate(0, Mathf.Sign(axis.x) * 30, 0);
            turning = Mathf.Abs(axis.x) > 0.40f;
        }
        if (right.TryGetFeatureValue(CommonUsages.triggerButton, out bool trigger))
        {
            Vector3 origin = tour.view.transform.position;
            Vector3 direction = tour.view.transform.forward;
            if (right.TryGetFeatureValue(CommonUsages.devicePosition, out Vector3 hand) &&
                right.TryGetFeatureValue(CommonUsages.deviceRotation, out Quaternion angle))
            {
                origin = transform.TransformPoint(hand + Vector3.up * (tour.view.transform.localPosition.y > 1 && hand.y < 0.55f ? 1.65f : 0));
                direction = transform.TransformDirection(angle * Vector3.forward);
            }
            if (trigger && !clicked) tour.TryReadMarker(new Ray(origin, direction));
            clicked = trigger;
        }
        if (right.TryGetFeatureValue(CommonUsages.primaryButton, out bool primary))
        {
            if (primary && !timing) tour.CycleWeather();
            timing = primary;
        }
    }

    private void OnDestroy()
    {
        if (started && manager) { manager.StopSubsystems(); manager.DeinitializeLoader(); }
    }
}
